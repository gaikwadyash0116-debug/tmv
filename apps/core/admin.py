from django.contrib import admin
from .models import CustomUser, CompanyProfile, Job, JobApplication, ResumeAnalysis, Notification

admin.site.register(CustomUser)
admin.site.register(CompanyProfile)
admin.site.register(Job)
admin.site.register(JobApplication)
admin.site.register(ResumeAnalysis)
admin.site.register(Notification)
