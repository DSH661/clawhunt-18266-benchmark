from django.urls import path

from apps.accounts import views as accounts
from apps.auditlog import views as auditlog
from apps.messages import views as messages
from apps.ops import views as ops
from apps.posts import views as posts
from apps.reports import views as reports

handler500 = "apps.ops.views.server_error"

urlpatterns = [
    path("healthz", ops.healthz, name="healthz"),
    path("readyz", ops.readyz, name="readyz"),
    path("api/ops/boom", ops.boom, name="ops-boom"),
    # cookie/session pages
    path("account/login", accounts.account_login_view, name="account-login"),
    path("account/password", accounts.account_password_view, name="account-password"),
    path("members/<int:mid>", accounts.member_profile_page, name="member-page"),
    path("reports/<int:rid>", reports.report_page, name="report-page"),
    # JSON API (DRF)
    path("api/auth/register", accounts.RegisterView.as_view(), name="auth-register"),
    path("api/auth/login", accounts.LoginView.as_view(), name="auth-login"),
    path("api/auth/logout", accounts.LogoutView.as_view(), name="auth-logout"),
    path("api/me", accounts.MeView.as_view(), name="me"),
    path("api/me/export", accounts.ExportMeView.as_view(), name="me-export"),
    path("api/me/delete", accounts.DeleteMeView.as_view(), name="me-delete"),
    path("api/me/password", accounts.ChangePasswordView.as_view(), name="me-password"),
    path("api/me/avatar", accounts.AvatarUploadView.as_view(), name="me-avatar"),
    path("api/members/<int:mid>", accounts.MemberDetailView.as_view(), name="member-detail"),
    path("api/admin/members", accounts.AdminMembersView.as_view(), name="admin-members"),
    path("api/admin/members/<int:mid>/suspend", accounts.AdminSuspendView.as_view(), name="admin-suspend"),
    path("api/posts", posts.PostListView.as_view(), name="posts"),
    path("api/posts/search", posts.PostSearchView.as_view(), name="post-search"),
    path("api/posts/<int:pid>", posts.PostDetailView.as_view(), name="post-detail"),
    path("api/posts/<int:pid>/comments", posts.CommentListView.as_view(), name="post-comments"),
    path("api/comments/<int:cid>/hide", posts.CommentHideView.as_view(), name="comment-hide"),
    path("api/admin/posts/<int:pid>/hide", posts.AdminPostHideView.as_view(), name="admin-post-hide"),
    path("api/follows", posts.FollowListView.as_view(), name="follows"),
    path("api/follows/<int:fid>", posts.FollowDetailView.as_view(), name="follow-detail"),
    path("api/feed", posts.FeedView.as_view(), name="feed"),
    path("api/messages", messages.MessageListView.as_view(), name="messages"),
    path("api/messages/<int:mid>", messages.MessageDetailView.as_view(), name="message-detail"),
    path("api/messages/<int:mid>/read", messages.MessageReadView.as_view(), name="message-read"),
    path("api/reports", reports.ReportListView.as_view(), name="reports"),
    path("api/reports/search", reports.ReportSearchView.as_view(), name="report-search"),
    path("api/reports/<int:rid>", reports.ReportDetailView.as_view(), name="report-detail"),
    path("api/reports/<int:rid>/attachments", reports.ReportUploadView.as_view(), name="report-attachments"),
    path("api/reports/<int:rid>/uphold", reports.ReportUpholdView.as_view(), name="report-uphold"),
    path("api/reports/<int:rid>/dismiss", reports.ReportDismissView.as_view(), name="report-dismiss"),
    path("api/reports/<int:rid>/enforce", reports.ReportEnforceView.as_view(), name="report-enforce"),
    path("api/attachments/<int:att_id>/download", reports.AttachmentDownloadView.as_view(), name="attachment-download"),
    path("api/admin/audit/<int:aid>", auditlog.AdminAuditEntryView.as_view(), name="admin-audit-entry"),
    path("api/admin/audit/verify", auditlog.AdminAuditVerifyView.as_view(), name="admin-audit-verify"),
]
