from django.urls import path

from approvals import api as approvals_api
from documents import api, views

urlpatterns = [
    path("incoming/", views.document_list, {"box": "incoming"}, name="edo_incoming"),
    path("my/", views.document_list, {"box": "my"}, name="edo_my"),
    path("registry/", views.document_list, {"box": "registry"}, name="edo_registry"),
    path("control/", views.document_list, {"box": "control"}, name="edo_control"),
    path("approvals/", views.document_list, {"box": "approvals"}, name="edo_approvals"),
    path("signing/", views.document_list, {"box": "signing"}, name="edo_signing"),
    path("outgoing/", views.document_list, {"box": "outgoing"}, name="edo_outgoing"),
    path("awaiting/", views.document_list, {"box": "awaiting"}, name="edo_awaiting"),
    path("drafts/new/", views.draft_new, name="edo_draft_new"),
    path("appeals/", views.document_list, {"box": "appeals"}, name="edo_appeals"),
    path("appeals/new/", views.appeal_new, name="edo_appeal_new"),
    path("documents/new/", views.document_new, name="edo_document_new"),
    path("documents/<int:pk>/", views.document_detail, name="edo_document_detail"),
    path("documents/<int:pk>/files/<int:file_id>/", views.document_file_download, name="edo_file_download"),

    path("api/documents/", api.document_list, name="edo_api_documents"),
    path("api/documents/create/", api.document_create, name="edo_api_document_create"),
    path("api/documents/<int:pk>/files/", api.document_add_files, name="edo_api_document_files"),
    path("api/documents/<int:pk>/send/", api.document_send, name="edo_api_document_send"),
    path("api/documents/<int:pk>/acknowledge/", api.document_acknowledge, name="edo_api_document_acknowledge"),
    path("api/documents/<int:pk>/cancel/", api.document_cancel, name="edo_api_document_cancel"),
    path("api/lookups/", api.lookups, name="edo_api_lookups"),
    path("api/appeals/create/", api.appeal_create, name="edo_api_appeal_create"),

    path("api/documents/<int:pk>/resolutions/", api.resolution_create, name="edo_api_resolution_create"),
    path("api/resolutions/<int:pk>/accept/", api.resolution_accept, name="edo_api_resolution_accept"),
    path("api/resolutions/<int:pk>/return/", api.resolution_return, name="edo_api_resolution_return"),
    path("api/resolutions/<int:pk>/retake/", api.resolution_retake, name="edo_api_resolution_retake"),
    path("api/resolutions/<int:pk>/uncontrol/", api.resolution_uncontrol, name="edo_api_resolution_uncontrol"),
    path("api/resolutions/<int:pk>/cancel/", api.resolution_cancel, name="edo_api_resolution_cancel"),

    path("api/drafts/create/", approvals_api.draft_create, name="edo_api_draft_create"),
    path("api/documents/<int:pk>/route/", approvals_api.route_set, name="edo_api_route_set"),
    path("api/documents/<int:pk>/route/start/", approvals_api.route_start, name="edo_api_route_start"),
    path("api/documents/<int:pk>/route/cancel/", approvals_api.route_cancel, name="edo_api_route_cancel"),
    path("api/documents/<int:pk>/decide/", approvals_api.decide, name="edo_api_decide"),
    path("api/documents/<int:pk>/sign/challenge/", approvals_api.sign_challenge, name="edo_api_sign_challenge"),
    path("api/documents/<int:pk>/sign/", approvals_api.sign, name="edo_api_sign"),
    path("api/documents/<int:pk>/refuse-sign/", approvals_api.refuse_signing, name="edo_api_refuse_sign"),
    path("api/documents/<int:pk>/accept-arrival/", approvals_api.accept_arrival, name="edo_api_accept_arrival"),
]
