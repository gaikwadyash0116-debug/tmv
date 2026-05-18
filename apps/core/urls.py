from django.urls import path
from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard_router, name="dashboard"),

    # Student
    path("student/", views.student_dashboard, name="student_dashboard"),
    path("student/resume/", views.student_resume, name="student_resume"),
    path("student/jobs/", views.student_jobs, name="student_jobs"),
    path("student/apply/<int:job_id>/", views.apply_job, name="apply_job"),
    path("student/applications/", views.student_applications, name="student_applications"),
    path("student/skill-gap/", views.student_skill_gap, name="student_skill_gap"),

    # Company
    path("company/", views.company_dashboard, name="company_dashboard"),
    path("company/job/new/", views.job_create, name="job_create"),
    # path("company/job/new/", views.job_create, name="job_post"),
    path("company/job/<int:job_id>/close/", views.job_close, name="job_close"),
    path("company/applications/", views.company_applications, name="company_applications"),
    path("company/shortlist/<int:app_id>/<str:new_status>/", views.update_application_status, name="update_application_status"),
    path("company/profile/", views.company_profile_view, name="company_profile"),
    path( "company/shortlisted/",views.shortlisted_students,name="shortlisted_students"),
    path( "company/selected/",views.selected_students,name="selected_students"),

    # Admin
    path("admin-panel/", views.admin_dashboard, name="admin_dashboard"),
    path("admin-panel/shortlist/", views.admin_shortlist, name="admin_shortlist"),
    path("admin-panel/applications-chart/", views.applications_chart_data, name="applications_chart_data"),

    # Notifications
    path("notifications/", views.notifications_view, name="notifications"),
    path("notifications/<int:n_id>/read/", views.mark_notification_read, name="mark_notification_read"),
]
