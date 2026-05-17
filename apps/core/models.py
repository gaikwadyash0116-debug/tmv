from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import FileExtensionValidator
from django.utils import timezone


class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ("student", "Student"),
        ("company", "Company"),
        ("admin", "Admin"),
    )
    name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="student")
    avatar_url = models.URLField(blank=True, default="")
    education_level = models.CharField(max_length=80, blank=True, default="")
    graduation_year = models.CharField(max_length=10, blank=True, default="")
    profile_completion = models.IntegerField(default=20)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    def __str__(self):
        return f"{self.name or self.username} ({self.role})"


class CompanyProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name="company_profile")
    company_name = models.CharField(max_length=200)
    industry = models.CharField(max_length=120, blank=True, default="")
    website = models.URLField(blank=True, default="")
    logo = models.ImageField(upload_to="logos/", blank=True, null=True)
    description = models.TextField(blank=True, default="")
    location = models.CharField(max_length=200, blank=True, default="")
    posted_jobs_count = models.IntegerField(default=0)

    def __str__(self):
        return self.company_name


class Job(models.Model):
    STATUS_CHOICES = (("active", "Active"), ("closed", "Closed"))
    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name="jobs")
    title = models.CharField(max_length=200)
    description = models.TextField()
    requirements_skills = models.TextField(help_text="Comma separated skills")
    salary = models.CharField(max_length=80, blank=True, default="")
    location = models.CharField(max_length=120, blank=True, default="")
    experience_required = models.CharField(max_length=80, blank=True, default="0-2 years")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def skills_list(self):
        return [s.strip() for s in self.requirements_skills.split(",") if s.strip()]

    def __str__(self):
        return self.title


class JobApplication(models.Model):
    STATUS_CHOICES = (
        ("applied", "Applied"),
        ("shortlisted", "Shortlisted"),
        ("selected", "Selected"),
        ("rejected", "Rejected"),
    )
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="applications")
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    match_score = models.IntegerField(default=0)
    skills_match = models.IntegerField(default=0)        # out of 50
    experience_score = models.IntegerField(default=0)    # out of 30
    education_score = models.IntegerField(default=0)     # out of 20
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="applied")
    applied_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("user", "job")
        ordering = ["-match_score", "-applied_at"]

    def __str__(self):
        return f"{self.user.username} -> {self.job.title} ({self.match_score}%)"


class ResumeAnalysis(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name="resume")
    # resume_file = models.FileField(upload_to="resumes/",validators=[FileExtensionValidator(["pdf", "doc", "docx"])],blank=True,null=True,) 
    resume_file = models.FileField(
    upload_to="resumes/",
    validators=[
        FileExtensionValidator(
            ["pdf", "doc", "docx"]
         )
         ],
         blank=True,
         null=True,
           )
    raw_text = models.TextField(blank=True, default="")
    ats_score = models.IntegerField(default=0)
    detected_skills = models.TextField(blank=True, default="")
    missing_skills = models.TextField(blank=True, default="")
    experience_years = models.FloatField(default=0)
    education_level = models.CharField(max_length=80, blank=True, default="")
    recommendations = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    def detected_skills_list(self):
        return [s.strip() for s in self.detected_skills.split(",") if s.strip()]

    def missing_skills_list(self):
        return [s.strip() for s in self.missing_skills.split(",") if s.strip()]


class Notification(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=300)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
