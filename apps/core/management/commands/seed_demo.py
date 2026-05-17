""""
Seed demo data for Career Match Hub.
Idempotent — safe to run multiple times.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from apps.core.models import CustomUser, CompanyProfile, Job, JobApplication, ResumeAnalysis, Notification
from apps.core.utils import compute_match, analyze_resume


COMPANIES_DATA = [
    {"username": "techsol", "email": "hr@techsolutions.com", "name": "Tech Solutions HR",
     "company_name": "Tech Solutions Inc.", "industry": "Software",
     "location": "Bangalore, India", "description": "Leading software product company.",
     "website": "https://techsolutions.example.com"},
    {"username": "innovatex", "email": "hr@innovatex.com", "name": "InnovateX HR",
     "company_name": "InnovateX Pvt. Ltd.", "industry": "AI / ML",
     "location": "Hyderabad, India", "description": "AI-first product studio.",
     "website": "https://innovatex.example.com"},
    {"username": "dataminds", "email": "hr@dataminds.com", "name": "Data Minds HR",
     "company_name": "Data Minds", "industry": "Analytics",
     "location": "Pune, India", "description": "Data analytics consulting.",
     "website": "https://dataminds.example.com"},
]

JOBS_DATA = [
    # (company_idx, title, skills, salary, location, status, description)
    (0, "Software Engineer", "Python, Django, SQL, Git, REST", "₹10-15 LPA", "Bangalore", "active",
     "Build scalable backend services for our SaaS platform."),
    (0, "Frontend Developer", "JavaScript, React, HTML, CSS, Git", "₹8-12 LPA", "Remote", "closed",
     "Craft pixel-perfect, accessible UIs."),
    (1, "Data Analyst", "Python, SQL, Pandas, Numpy, ML", "₹9-14 LPA", "Hyderabad", "active",
     "Analyze large datasets and build dashboards."),
    (1, "Backend Developer", "Node.js, Express, MongoDB, Docker, AWS", "₹12-18 LPA", "Hyderabad", "active",
     "Design and ship microservices."),
    (2, "ML Engineer", "Python, ML, Tensorflow, AWS, Docker", "₹14-20 LPA", "Pune", "active",
     "Build ML pipelines and deploy models in production."),
]

STUDENTS_DATA = [
    {"username": "rahul", "email": "rahul@example.com", "name": "Rahul Kumar",
     "education": "B.Tech CSE", "year": "2024",
     "resume": """Rahul Kumar — B.Tech CSE, 2024.
     Skills: Python, Django, SQL, Git, HTML, CSS, JavaScript.
     Experience: 1.5 years as a backend intern building Django REST APIs.
     Projects: 3 major projects including a job portal and an inventory system.
     Education: B.Tech in Computer Science."""},
    {"username": "priya", "email": "priya@example.com", "name": "Priya Verma",
     "education": "B.Tech IT", "year": "2024",
     "resume": """Priya Verma — B.Tech IT, 2024.
     Skills: JavaScript, React, Node.js, Express, MongoDB, HTML, CSS, Git.
     Experience: 2 years as a full-stack developer at a startup.
     Projects: E-commerce SPA, real-time chat app.
     Education: B.Tech in Information Technology."""},
    {"username": "aman", "email": "aman@example.com", "name": "Aman Sharma",
     "education": "B.Tech CSE", "year": "2023",
     "resume": """Aman Sharma — B.Tech CSE, 2023.
     Skills: Python, ML, Tensorflow, Pandas, Numpy, SQL, AWS, Docker.
     Experience: 2.5 years as a Machine Learning engineer.
     Projects: Recommendation engine, NLP chatbot, image classifier.
     Education: B.Tech in Computer Science."""},
]


class Command(BaseCommand):
    help = "Seed demo data for Career Match Hub"

    @transaction.atomic
    def handle(self, *args, **options):
        # Admin
        if not CustomUser.objects.filter(username="admin").exists():
            admin = CustomUser.objects.create_superuser(
                username="admin", email="admin@careermatch.io", password="Admin@123",
                name="Platform Admin", role="admin",
            )
            self.stdout.write(self.style.SUCCESS(f"Admin created: admin / Admin@123"))
        else:
            admin = CustomUser.objects.get(username="admin")
            admin.role = "admin"
            admin.save()

        # Companies
        company_profiles = []
        for cd in COMPANIES_DATA:
            user, created = CustomUser.objects.get_or_create(
                username=cd["username"],
                defaults={"email": cd["email"], "name": cd["name"], "role": "company"},
            )
            if created:
                user.set_password("Company@123")
                user.save()
            profile, _ = CompanyProfile.objects.get_or_create(
                user=user,
                defaults={
                    "company_name": cd["company_name"], "industry": cd["industry"],
                    "location": cd["location"], "description": cd["description"],
                    "website": cd["website"],
                },
            )
            company_profiles.append(profile)

        # Jobs
        all_jobs = []
        for c_idx, title, skills, salary, location, status, desc in JOBS_DATA:
            job, _ = Job.objects.get_or_create(
                company=company_profiles[c_idx], title=title,
                defaults={
                    "description": desc, "requirements_skills": skills,
                    "salary": salary, "location": location, "status": status,
                    "experience_required": "1-3 years",
                },
            )
            all_jobs.append(job)
        for p in company_profiles:
            p.posted_jobs_count = p.jobs.count()
            p.save(update_fields=["posted_jobs_count"])

        # Students + resume analyses + applications
        for sd in STUDENTS_DATA:
            user, created = CustomUser.objects.get_or_create(
                username=sd["username"],
                defaults={
                    "email": sd["email"], "name": sd["name"], "role": "student",
                    "education_level": sd["education"], "graduation_year": sd["year"],
                    "profile_completion": 80,
                },
            )
            if created:
                user.set_password("Student@123")
                user.save()

            resume, _ = ResumeAnalysis.objects.get_or_create(user=user)
            result = analyze_resume(sd["resume"])
            resume.raw_text = sd["resume"]
            resume.ats_score = result["ats_score"]
            resume.detected_skills = ", ".join(result["detected_skills"])
            resume.experience_years = result["experience_years"]
            resume.education_level = result["education_level"] or sd["education"]
            resume.recommendations = result["recommendations"]

            # missing skills against active jobs pool
            req_pool = set()
            for j in Job.objects.filter(status="active"):
                for s in j.skills_list():
                    req_pool.add(s.lower())
            user_set = {s.lower() for s in result["detected_skills"]}
            resume.missing_skills = ", ".join(sorted(req_pool - user_set))
            resume.save()

            # Apply to all active jobs with computed scores
            for job in Job.objects.filter(status="active"):
                m = compute_match(resume.detected_skills, job.requirements_skills,
                                  resume.experience_years, resume.education_level)
                # bias status based on score
                status = "applied"
                if m["match_score"] >= 85:
                    status = "shortlisted"
                if m["match_score"] >= 92 and user.username == "aman" and job.title == "ML Engineer":
                    status = "selected"
                JobApplication.objects.update_or_create(
                    user=user, job=job,
                    defaults={
                        "match_score": m["match_score"],
                        "skills_match": m["skills_match"],
                        "experience_score": m["experience_score"],
                        "education_score": m["education_score"],
                        "status": status,
                    },
                )

            # Welcome notification
            if not user.notifications.exists():
                Notification.objects.create(user=user, message=f"Welcome to Career Match Hub, {user.name}!")
                Notification.objects.create(user=user, message=f"Your resume scored {resume.ats_score}% on our ATS.")

        # Stagger application dates across last 6 months for chart
        from django.utils import timezone
        from datetime import timedelta
        import random
        random.seed(7)
        apps = list(JobApplication.objects.all())
        for i, a in enumerate(apps):
            days_back = random.randint(0, 170)
            a.applied_at = timezone.now() - timedelta(days=days_back)
            a.save(update_fields=["applied_at"])

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {CompanyProfile.objects.count()} companies, "
            f"{Job.objects.count()} jobs, "
            f"{CustomUser.objects.filter(role='student').count()} students, "
            f"{JobApplication.objects.count()} applications."
        ))
