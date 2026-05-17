from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponseForbidden
from django.db.models import Count, Q
from django.utils import timezone
import pdfplumber
import docx
from urllib3 import request
from docx import Document
from datetime import datetime, timedelta

from .models import CustomUser, CompanyProfile, Job, JobApplication, ResumeAnalysis, Notification
from .utils import compute_match, analyze_resume, parse_skill_list


# ---------- AUTH ----------
def landing(request):
    return render(request, "landing.html")

def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return redirect("dashboard")
        messages.error(request, "Invalid username or password.")
    return render(request, "login.html")


def register_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        name = request.POST.get("name", "").strip()
        password = request.POST.get("password", "")
        role = request.POST.get("role", "student")
        company_name = request.POST.get("company_name", "").strip()

        if not username or not email or not password:
            messages.error(request, "All required fields must be filled.")
            return render(request, "register.html")
        if CustomUser.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return render(request, "register.html")
        if CustomUser.objects.filter(email=email).exists():
            messages.error(request, "Email already registered.")
            return render(request, "register.html")

        user = CustomUser.objects.create_user(
            username=username, email=email, password=password,
            name=name, role=role,
        )
        if role == "company":
            CompanyProfile.objects.create(
                user=user, company_name=company_name or f"{name or username} Co."
            )
        else:
            ResumeAnalysis.objects.create(user=user)
        login(request, user)
        return redirect("dashboard")
    return render(request, "register.html")


def logout_view(request):
    logout(request)
    return redirect("landing")


@login_required(login_url="/api/login/")
def dashboard_router(request):
    if request.user.role == "company":
        return redirect("company_dashboard")
    if request.user.role == "admin" or request.user.is_superuser:
        return redirect("admin_dashboard")
    return redirect("student_dashboard")


# ---------- STUDENT ----------
def _require_role(user, role):
    if role == "admin":
        return user.role == "admin" or user.is_superuser
    return user.role == role


@login_required(login_url="/api/login/")
def student_dashboard(request):
    if not _require_role(request.user, "student"):
        return HttpResponseForbidden("Student access only.")

    resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)
    user_skills = resume.detected_skills_list()

    # Compute matches against all active jobs
    active_jobs = Job.objects.filter(status="active").select_related("company")
    job_matches = []
    for job in active_jobs:
        m = compute_match(
            user_skills_text=", ".join(user_skills),
            required_skills_text=job.requirements_skills,
            experience_years=resume.experience_years,
            education_level=resume.education_level,
        )
        job_matches.append({"job": job, **m})
    job_matches.sort(key=lambda x: x["match_score"], reverse=True)

    # Skill gap: aggregate missing skills across top 5 jobs
    missing_pool = []
    for jm in job_matches[:5]:
        missing_pool.extend(jm["missing_skills"])
    seen = set()
    missing_unique = []
    for s in missing_pool:
        if s not in seen:
            missing_unique.append(s)
            seen.add(s)

    context = {
        "resume": resume,
        "user_skills": user_skills,
        "missing_skills": missing_unique[:8],
        "top_matches": job_matches[:5],
        "applications_count": request.user.applications.count(),
        "shortlisted_count": request.user.applications.filter(status__in=["shortlisted", "selected"]).count(),
    }
    return render(request, "student_dashboard.html", context)


def extract_pdf_text(file):
    text = ""
    with pdfplumber.open(file) as pdf:
        for page in pdf.pages:
            text += page.extract_text() or ""
    return text

def extract_docx_text(file):
    doc = docx.Document(file)
    return "\n".join([para.text for para in doc.paragraphs])


@login_required(login_url="/api/login/")
def student_resume(request):

    if not _require_role(request.user, "student"):
        return HttpResponseForbidden()

    resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)

    if request.method == "POST":

        text = request.POST.get("resume_text", "").strip()
        resume_file = request.FILES.get("resume_file")

        extracted_text = ""

        # =========================
        # FILE PROCESSING (NEW FIX)
        # =========================
        if resume_file:
            resume.resume_file = resume_file
            resume.save()

            # PDF
            if resume_file.name.endswith(".pdf"):
                extracted_text = extract_pdf_text(resume_file)

            # DOCX
            elif resume_file.name.endswith(".docx"):
                extracted_text = extract_docx_text(resume_file)

        # =========================
        # PRIORITY TEXT LOGIC
        # =========================
        final_text = text if text else extracted_text

        # =========================
        # ANALYSIS BLOCK
        # =========================
        if final_text:

            result = analyze_resume(final_text)

            resume.raw_text = final_text
            resume.ats_score = result["ats_score"]
            resume.detected_skills = ", ".join(result["detected_skills"])
            resume.experience_years = result["experience_years"]
            resume.education_level = result["education_level"]
            resume.recommendations = result["recommendations"]

            # Missing skills
            req_pool = set()

            for j in Job.objects.filter(status="active"):
                for s in j.skills_list():
                    req_pool.add(s.lower())

            user_set = {
                s.lower() for s in result["detected_skills"]
            }

            resume.missing_skills = ", ".join(
                sorted(req_pool - user_set)
            )

            resume.save()

            request.user.profile_completion = min(
                100,
                max(request.user.profile_completion, 80)
            )
            request.user.save(update_fields=["profile_completion"])

            Notification.objects.create(
                user=request.user,
                message=f"Resume analyzed — ATS score {resume.ats_score}%"
            )

            messages.success(
                request,
                f"Resume analyzed! ATS score: {resume.ats_score}%"
            )

            return redirect("student_dashboard")

        # =========================
        # FILE ONLY UPLOAD (NO TEXT)
        # =========================
        elif resume_file:

            resume.save()

            Notification.objects.create(
                user=request.user,
                message="Resume file uploaded successfully"
            )

            messages.success(
                request,
                "Resume file uploaded successfully!"
            )

            return redirect("student_resume")

        messages.error(
            request,
            "Please paste resume text or upload resume file."
        )

    return render(
        request,
        "student_resume.html",
        {"resume": resume}
    )



# @login_required(login_url="/api/login/")
# def student_resume(request):

#     if not _require_role(request.user, "student"):
#         return HttpResponseForbidden()

#     resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)

#     if request.method == "POST":

#         text = request.POST.get("resume_text", "").strip()
#         resume_file = request.FILES.get("resume_file")

#         # # Save uploaded file
#         # if resume_file:
#         #     resume.resume_file = resume_file
        
#         # Save uploaded file
#         if resume_file:
#                 resume.resume_file = resume_file
#                 resume.save()

#         # If resume text entered
#         if text:

#             result = analyze_resume(text)

#             resume.raw_text = text
#             resume.ats_score = result["ats_score"]
#             resume.detected_skills = ", ".join(result["detected_skills"])
#             resume.experience_years = result["experience_years"]
#             resume.education_level = result["education_level"]
#             resume.recommendations = result["recommendations"]

#             # Compute missing skills
#             req_pool = set()

#             for j in Job.objects.filter(status="active"):
#                 for s in j.skills_list():
#                     req_pool.add(s.lower())

#             user_set = {
#                 s.lower() for s in result["detected_skills"]
#             }

#             resume.missing_skills = ", ".join(
#                 sorted(req_pool - user_set)
#             )

#             resume.save()

#             # Profile completion
#             request.user.profile_completion = min(
#                 100,
#                 max(request.user.profile_completion, 80)
#             )

#             request.user.save(
#                 update_fields=["profile_completion"]
#             )

#             Notification.objects.create(
#                 user=request.user,
#                 message=f"Resume analyzed — ATS score {resume.ats_score}%"
#             )

#             messages.success(
#                 request,
#                 f"Resume analyzed! ATS score: {resume.ats_score}%"
#             )

#             return redirect("student_dashboard")

#         # If only file uploaded
#           # File upload only
#         elif resume_file:

#                 resume.save()

#         Notification.objects.create(
#             user=request.user,
#             message="Resume file uploaded successfully"
#          )

#         messages.success(
#               request,
#               "Resume file uploaded successfully!"
#                  )

#         return redirect("student_resume")

#         messages.error(
#             request,
#             "Please paste resume text or upload resume file."
#         )

#     return render(
#         request,
#         "student_resume.html",
#         {"resume": resume}
#     )

@login_required(login_url="/api/login/")
def student_jobs(request):
    if not _require_role(request.user, "student"):
        return HttpResponseForbidden()
    resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)
    user_skills_text = resume.detected_skills
    jobs = Job.objects.filter(status="active").select_related("company")
    job_matches = []
    for job in jobs:
        m = compute_match(user_skills_text, job.requirements_skills,
                          resume.experience_years, resume.education_level)
        already_applied = JobApplication.objects.filter(user=request.user, job=job).exists()
        job_matches.append({"job": job, **m, "applied": already_applied})
    job_matches.sort(key=lambda x: x["match_score"], reverse=True)
    return render(request, "student_jobs.html", {"job_matches": job_matches})


@login_required(login_url="/api/login/")
def apply_job(request, job_id):
    if not _require_role(request.user, "student"):
        return HttpResponseForbidden()
    job = get_object_or_404(Job, id=job_id, status="active")
    resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)
    m = compute_match(resume.detected_skills, job.requirements_skills,
                      resume.experience_years, resume.education_level)
    app, created = JobApplication.objects.get_or_create(
        user=request.user, job=job,
        defaults={
            "match_score": m["match_score"],
            "skills_match": m["skills_match"],
            "experience_score": m["experience_score"],
            "education_score": m["education_score"],
        },
    )
    if created:
        Notification.objects.create(
            user=request.user,
            message=f"Application submitted for {job.title} at {job.company.company_name} ({m['match_score']}% match)",
        )
        Notification.objects.create(
            user=job.company.user,
            message=f"New applicant {request.user.name or request.user.username} for {job.title} ({m['match_score']}% match)",
        )
        messages.success(request, f"Applied to {job.title}! Match score: {m['match_score']}%")
    else:
        messages.info(request, "You have already applied to this job.")
    return redirect("student_applications")


@login_required(login_url="/api/login/")
def student_applications(request):
    if not _require_role(request.user, "student"):
        return HttpResponseForbidden()
    apps = request.user.applications.select_related("job", "job__company").all()
    return render(request, "student_applications.html", {"applications": apps})


@login_required(login_url="/api/login/")
def student_skill_gap(request):
    if not _require_role(request.user, "student"):
        return HttpResponseForbidden()
    resume, _ = ResumeAnalysis.objects.get_or_create(user=request.user)
    return render(request, "student_skill_gap.html", {"resume": resume})


# ---------- COMPANY ----------

def get_company_profile(user):
    profile, _ = CompanyProfile.objects.get_or_create(user=user)
    return profile

@login_required(login_url="/api/login/")
def company_dashboard(request):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden("Company access only.")
    profile = get_company_profile(request.user)
    jobs = profile.jobs.annotate(
        applicants=Count("applications", distinct=True),
        shortlisted=Count("applications", filter=Q(applications__status__in=["shortlisted", "selected"]), distinct=True),
    ).order_by("-created_at")

    shortlisted_apps = JobApplication.objects.filter(
        job__company=profile, status__in=["shortlisted", "selected"]
    ).select_related("user", "job").order_by("-match_score")[:10]

    context = {
        "profile": profile,
        "jobs": jobs,
        "shortlisted": shortlisted_apps,
        "total_active": jobs.filter(status="active").count(),
        "total_applicants": JobApplication.objects.filter(job__company=profile).count(),
    }
    return render(request, "company_dashboard.html", context)


@login_required(login_url="/api/login/")
def job_create(request):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden()
    profile = get_company_profile(request.user)
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()
        skills = request.POST.get("requirements_skills", "").strip()
        salary = request.POST.get("salary", "").strip()
        location = request.POST.get("location", "").strip()
        experience = request.POST.get("experience_required", "0-2 years").strip()
        if not title or not skills:
            messages.error(request, "Title and required skills are mandatory.")
            return render(request, "job_form.html")
        job = Job.objects.create(
            company=profile, title=title, description=description,
            requirements_skills=skills, salary=salary, location=location,
            experience_required=experience, status="active",
        )
        profile.posted_jobs_count = profile.jobs.count()
        profile.save(update_fields=["posted_jobs_count"])
        messages.success(request, f"Job '{job.title}' posted successfully!")
        return redirect("company_dashboard")
    return render(request, "job_form.html")


@login_required(login_url="/api/login/")
def job_close(request, job_id):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden()
    job = get_object_or_404(Job, id=job_id, company__user=request.user)
    job.status = "closed" if job.status == "active" else "active"
    job.save(update_fields=["status"])
    messages.success(request, f"Job '{job.title}' is now {job.status}.")
    return redirect("company_dashboard")


@login_required(login_url="/api/login/")
def company_applications(request):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden()
    profile = get_company_profile(request.user)
    apps = JobApplication.objects.filter(job__company=profile).select_related("user", "job").order_by("-match_score")
    return render(request, "company_applications.html", {"applications": apps})


@login_required(login_url="/api/login/")
def update_application_status(request, app_id, new_status):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden()
    app = get_object_or_404(JobApplication, id=app_id, job__company__user=request.user)
    if new_status in {"applied", "shortlisted", "selected", "rejected"}:
        app.status = new_status
        app.save(update_fields=["status"])
        Notification.objects.create(
            user=app.user,
            message=f"Your application for {app.job.title} was marked as {new_status.title()}",
        )
        messages.success(request, f"Application updated to {new_status}.")
    return redirect("company_dashboard")


@login_required(login_url="/api/login/")
def company_profile_view(request):
    if not _require_role(request.user, "company"):
        return HttpResponseForbidden()
    profile = get_company_profile(request.user)
    if request.method == "POST":
        profile.company_name = request.POST.get("company_name", profile.company_name)
        profile.industry = request.POST.get("industry", profile.industry)
        profile.website = request.POST.get("website", profile.website)
        profile.location = request.POST.get("location", profile.location)
        profile.description = request.POST.get("description", profile.description)
        if request.FILES.get("logo"):
            profile.logo = request.FILES["logo"]
        profile.save()
        messages.success(request, "Profile updated.")
        return redirect("company_profile")
    return render(request, "company_profile.html", {"profile": profile})


# ---------- ADMIN ----------
@login_required(login_url="/api/login/")
def admin_dashboard(request):
    if not _require_role(request.user, "admin"):
        return HttpResponseForbidden("Admin access only.")
    total_users = CustomUser.objects.filter(role="student").count()
    total_companies = CompanyProfile.objects.count()
    total_jobs = Job.objects.count()
    successful_hires = JobApplication.objects.filter(status="selected").count()
    recent_companies = CompanyProfile.objects.annotate(
        jobs_count=Count("jobs")
    ).order_by("-id")[:5]

    # top ranked candidates across all jobs
    ranked = JobApplication.objects.select_related("user", "job", "job__company").order_by("-match_score")[:10]

    context = {
        "total_users": total_users,
        "total_companies": total_companies,
        "total_jobs": total_jobs,
        "successful_hires": successful_hires,
        "recent_companies": recent_companies,
        "ranked_candidates": ranked,
    }
    return render(request, "admin_dashboard.html", context)


@login_required(login_url="/api/login/")
def admin_shortlist(request):
    if not _require_role(request.user, "admin"):
        return HttpResponseForbidden()
    if request.method == "POST":
        ids = request.POST.getlist("app_ids")
        JobApplication.objects.filter(id__in=ids).update(status="shortlisted")
        for app in JobApplication.objects.filter(id__in=ids).select_related("user", "job"):
            Notification.objects.create(user=app.user, message=f"You've been shortlisted for {app.job.title}!")
        messages.success(request, f"{len(ids)} candidates shortlisted.")
        return redirect("admin_dashboard")
    apps = JobApplication.objects.select_related("user", "job", "job__company").order_by("-match_score")[:50]
    return render(request, "admin_shortlist.html", {"applications": apps})


@login_required(login_url="/api/login/")
def applications_chart_data(request):
    """Return last 6 months of application counts as JSON for Chart.js."""
    if not _require_role(request.user, "admin"):
        return HttpResponseForbidden()
    today = timezone.now().date().replace(day=1)
    months = []
    counts = []
    for i in range(5, -1, -1):
        month_start = (today.replace(day=1) - timedelta(days=30 * i)).replace(day=1)
        next_month = (month_start + timedelta(days=32)).replace(day=1)
        c = JobApplication.objects.filter(applied_at__gte=month_start, applied_at__lt=next_month).count()
        months.append(month_start.strftime("%b"))
        counts.append(c)
    return JsonResponse({"labels": months, "data": counts})


# ---------- NOTIFICATIONS ----------
@login_required(login_url="/api/login/")
def notifications_view(request):
    notes = request.user.notifications.all()
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return render(request, "notifications.html", {"notifications": notes})


@login_required(login_url="/api/login/")
def mark_notification_read(request, n_id):
    n = get_object_or_404(Notification, id=n_id, user=request.user)
    n.is_read = True
    n.save(update_fields=["is_read"])
    return JsonResponse({"ok": True})
