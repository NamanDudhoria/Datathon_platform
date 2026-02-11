import os

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from core.datathon_schedule import datasets_released

# Allowed competition dataset filenames (whitelist)
ALLOWED_DATASET_FILES = {"train.csv", "transactions_datathon_ready.csv"}


def health(request):
    return JsonResponse({"status": "ok"})


def event_ended(request):
    """Shown when the datathon has ended (7:02 PM IST). Platform is locked; no re-entry until emergency unlock."""
    return render(request, "core/event_ended.html")


@login_required
def home(request):
    return render(request, "core/home.html")


def _get_achieved_flag_codes(user):
    """Return set of flag codes the user's team has achieved for the active event."""
    from events.models import Event, TeamMembership
    from flags.models import FlagProgress
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    achieved_codes = set()
    if event:
        membership = TeamMembership.objects.filter(user=user, team__event=event).select_related("team").first()
        if membership:
            team_member_ids = TeamMembership.objects.filter(team=membership.team).values_list("user_id", flat=True)
            achieved_codes = set(
                FlagProgress.objects.filter(
                    participant_id__in=team_member_ids,
                    flag__event=event,
                    flag__is_active=True,
                ).values_list("flag__code", flat=True)
            )
    return achieved_codes


@login_required
def code_page(request):
    """Code: redirect to Google Colab + download team notebook."""
    return render(request, "core/code.html")


@login_required
def resources(request):
    return render(request, "core/resources.html")


# Full task descriptions per flag (for Flags page) — Task, submission requirements, format
FLAG_DESCRIPTIONS = {
    "problem_statement": {
        "task": "Write a concise, well-structured problem statement that clearly explains:",
        "bullets": [
            "The objective of your machine learning project",
            "The nature of the dataset",
            "The proposed methodology",
            "The evaluation strategy",
            "The expected real-world impact",
        ],
        "footer": "Your response should demonstrate both technical understanding and practical relevance.",
        "format_note": "Submit in text or JSON.",
    },
    "data_cleaning": {
        "task": "Analyze the given dataset and present a clear summary of its structure, quality, and key patterns using exploratory data analysis (EDA).",
        "bullets": [
            "The size and structure of the dataset",
            "The types of variables (categorical, numerical, temporal)",
            "The presence of missing values, outliers, and class imbalance",
            "Important statistical trends and relationships",
            "Key visual insights derived from the data",
        ],
        "footer": "Use descriptive statistics and visualizations to support your analysis.",
        "format_note": "Submit in text or JSON.",
    },
    "baseline_signal": {
        "task": "Build and evaluate a baseline machine learning model to establish an initial performance benchmark for the given financial dataset.",
        "bullets": [
            "The baseline model used",
            "The training and validation approach",
            "The primary performance metric(s)",
            "The baseline score achieved",
            "A brief interpretation of results",
        ],
        "footer": "The baseline model should be simple, interpretable, and reproducible, serving as a reference point for future model improvements.",
        "format_note": "Submit in text or JSON.",
    },
    "transactional_gain": {
        "task": "Evaluate the impact of transaction-based and behavior-derived features on model performance by comparing results with and without these features.",
        "bullets": [
            "Your submission should demonstrate how incorporating sequential, frequency-based, or pattern-oriented information influences predictive accuracy and model reliability.",
            "Provide a clear comparison between: a model trained on basic/static features only; and a model trained on enhanced features derived from transactional or behavioral data.",
        ],
        "footer": None,
        "format_note": "Submit in text or JSON; comparison must be clearly defined and reproducible.",
    },
    "behavioral_heterogeneity": {
        "task": "Derive and submit a behavioral statistic from transactional or activity data that captures systematic differences in user behavior across individuals or groups.",
        "bullets": [
            "Your submission should demonstrate how behavioral patterns vary over time, frequency, intensity, or consistency, and how these variations can be summarized into a meaningful quantitative measure.",
        ],
        "footer": None,
        "format_note": "The statistic may be submitted in text or JSON format and must be clearly defined and interpretable.",
    },
    "temporal_awareness": {
        "task": "Analyze how key patterns, behaviors, or outcomes in the dataset change over time by computing and comparing meaningful statistics across multiple time periods.",
        "bullets": [
            "Your submission should demonstrate the ability to extract, summarize, and interpret temporal dynamics using time-based analysis.",
        ],
        "footer": None,
        "format_note": "The comparison or statistic may be submitted in text or JSON format and must be clearly defined and reproducible.",
    },
    "segment_sensitivity": {
        "task": "Analyze how model performance, behavior patterns, or outcome distributions vary across different subgroups (segments) within the dataset.",
        "bullets": [
            "Your submission should demonstrate the ability to identify meaningful segments and evaluate whether patterns, risks, or predictions differ systematically between them.",
        ],
        "footer": None,
        "format_note": "Segment-wise results may be submitted in text or JSON format and must be clearly defined and reproducible.",
    },
    "robustness": {
        "task": "Evaluate how stable and reliable your model and analytical results are under different data conditions, perturbations, and experimental settings.",
        "bullets": [
            "Your submission should demonstrate whether conclusions and performance remain consistent when inputs, samples, or parameters are varied.",
        ],
        "footer": None,
        "format_note": "The comparison for robustness or stability may be submitted in text or JSON format and must be clearly defined and reproducible.",
    },
    "key_insight": {
        "task": "Identify and present one high-impact, evidence-based insight derived from a complete analysis of a dataset.",
        "bullets": [
            "Combine analytical reasoning, statistical evidence, and practical interpretation to highlight a finding that is both meaningful and actionable.",
            "Deliverables: a concise explanation of the insight; at least one supporting numeric or statistical result.",
        ],
        "footer": "The submission must be clearly justified and reproducible.",
        "format_note": "The insight may be submitted in text or JSON format.",
    },
}


@login_required
def flags_page(request):
    """Flags collection: all flags with per-flag submission forms and unlocked status."""
    from events.models import Event
    from flags.models import Flag
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    achieved_codes = _get_achieved_flag_codes(request.user)
    flags = []
    if event:
        for f in Flag.objects.filter(event=event, is_active=True).order_by("order"):
            flags.append({
                "code": f.code,
                "name": f.name,
                "order": f.order,
                "achieved": f.code in achieved_codes,
                "desc": FLAG_DESCRIPTIONS.get(f.code),
            })
    return render(request, "core/flags.html", {"flags": flags, "achieved_codes": achieved_codes})


@never_cache
@login_required
def progress_flags(request):
    """Progress: flag progress tracking (X/N unlocked). Always fresh data."""
    from events.models import Event
    from flags.models import Flag
    achieved_codes = _get_achieved_flag_codes(request.user)
    event = Event.objects.filter(is_active=True).order_by("-start_at").first()
    achieved_list = []
    total_flags = 0
    if event:
        total_flags = Flag.objects.filter(event=event, is_active=True).count()
        if achieved_codes:
            flags = Flag.objects.filter(event=event, is_active=True, code__in=achieved_codes).order_by("order")
            achieved_list = [{"order": f.order, "name": f.name, "code": f.code} for f in flags]
    return render(
        request,
        "core/progress_flags.html",
        {
            "achieved_flags": achieved_list,
            "achieved_count": len(achieved_codes),
            "total_flags": total_flags,
        },
    )


@login_required
def participant_app(request):
    """Legacy URL; redirect to Code."""
    from django.shortcuts import redirect
    return redirect("code")


@login_required
def dataset_list(request):
    """List competition datasets; available from 9:00 AM IST on 7 Feb 2026."""
    if not datasets_released():
        return render(
            request,
            "core/dataset_list.html",
            {"datasets": [], "release_message": "Datasets release at 9:00 AM IST on 7 February 2026."},
        )
    datasets = [
        {"filename": "train.csv", "label": "Train dataset"},
        {"filename": "transactions_datathon_ready.csv", "label": "Transactions (datathon ready)"},
    ]
    return render(request, "core/dataset_list.html", {"datasets": datasets, "release_message": None})


@login_required
def dataset_download(request, filename):
    """Serve a competition dataset file from 9:00 AM IST on 7 Feb 2026; filename must be in whitelist."""
    if not datasets_released():
        return JsonResponse(
            {"error": "Datasets release at 9:00 AM IST on 7 February 2026."},
            status=403,
        )
    if filename not in ALLOWED_DATASET_FILES:
        raise Http404("Dataset not found.")
    path = os.path.join(settings.DATASET_DIR, filename)
    if not os.path.isfile(path):
        raise Http404("File not found.")
    f = open(path, "rb")
    try:
        return FileResponse(
            f,
            as_attachment=True,
            filename=filename,
            content_type="text/csv",
        )
    except Exception:
        f.close()
        raise
