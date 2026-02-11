import json
import os
import subprocess
import tempfile
from datetime import timedelta

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows: no cross-process lock

from django.conf import settings
from django.http import FileResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.datathon_schedule import datasets_released
from events.models import Team, TeamMembership

from .models import NotebookPresence, TeamNotebook
from .signals import EMPTY_NOTEBOOK, ensure_team_notebook_file

# Allowed dataset filenames for 7 PM ZIP and for API
ZIP_DATASET_FILES = ["train.csv", "transactions_datathon_ready.csv"]
ALLOWED_DATASET_FILES = {"train.csv", "transactions_datathon_ready.csv"}
IST = timezone.get_fixed_timezone(330)  # UTC+5:30 = 330 minutes

# Notebook execution: timeout (seconds), max code length, and max concurrent runs (free-tier EC2)
RUN_CELL_TIMEOUT = int(getattr(settings, "NOTEBOOK_RUN_TIMEOUT", 30))
RUN_CELL_MAX_CODE_LEN = 100_000
RUN_CELL_LOCK_FILE = os.path.join(settings.MEDIA_ROOT, ".notebook_run.lock")
RUN_CELL_MAX_CONCURRENT = int(getattr(settings, "NOTEBOOK_MAX_CONCURRENT_RUNS", 1))


def get_user_team(user):
    """Return the team for the current user in the active event, or None."""
    membership = (
        TeamMembership.objects.filter(user=user)
        .filter(team__event__is_active=True)
        .order_by("-team__event__start_at")
        .select_related("team", "team__event")
        .first()
    )
    return membership.team if membership else None


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dataset_file(request, filename):
    """Return a competition dataset file as raw CSV. Use from the notebook to load without downloading."""
    if not datasets_released():
        return Response(
            {"detail": "Datasets release at 9:00 AM IST on 7 February 2026."},
            status=status.HTTP_403_FORBIDDEN,
        )
    if filename not in ALLOWED_DATASET_FILES:
        return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
    path = os.path.join(settings.DATASET_DIR, filename)
    if not os.path.isfile(path):
        return Response({"detail": "File not found."}, status=status.HTTP_404_NOT_FOUND)
    f = open(path, "rb")
    try:
        return FileResponse(f, content_type="text/csv", as_attachment=False)
    except Exception:
        f.close()
        raise


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_team(request):
    """Return the current user's team for the active event (for participant app)."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team in active event."}, status=status.HTTP_404_NOT_FOUND)
    return Response({
        "id": team.id,
        "name": team.name,
        "event_id": team.event_id,
        "event_name": team.event.name,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def notebook_download(request):
    """Download the team's .ipynb file. User must be in the team."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team."}, status=status.HTTP_404_NOT_FOUND)
    tn, _ = TeamNotebook.objects.get_or_create(
        team=team,
        defaults={"content": dict(EMPTY_NOTEBOOK)},  # includes commented dataset-import cell
    )
    if not tn.file_path:
        ensure_team_notebook_file(tn)
    path = os.path.join(settings.MEDIA_ROOT, tn.file_path) if tn.file_path else None
    if not path or not os.path.isfile(path):
        ensure_team_notebook_file(tn)
        path = os.path.join(settings.MEDIA_ROOT, tn.file_path)
    if not os.path.isfile(path):
        return Response({"detail": "File not ready."}, status=status.HTTP_404_NOT_FOUND)
    filename = f"team_{team.id}.ipynb"
    f = open(path, "rb")
    try:
        return FileResponse(f, as_attachment=True, filename=filename, content_type="application/json")
    except Exception:
        f.close()
        raise


@api_view(["GET", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def notebook_content(request):
    """Get or update the team notebook content (JSON). For in-app collaboration."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team."}, status=status.HTTP_404_NOT_FOUND)
    tn, _ = TeamNotebook.objects.get_or_create(
        team=team,
        defaults={"content": dict(EMPTY_NOTEBOOK)},  # includes commented dataset-import cell
    )

    if request.method == "GET":
        return Response(tn.content if tn.content else dict(EMPTY_NOTEBOOK))

    if request.method in ("PUT", "PATCH"):
        try:
            data = request.data if isinstance(request.data, dict) else json.loads(request.body)
        except (TypeError, ValueError):
            return Response({"detail": "Invalid JSON."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(data, dict):
            return Response({"detail": "Invalid notebook format."}, status=status.HTTP_400_BAD_REQUEST)
        tn.content = data
        tn.save(update_fields=["content", "updated_at"])
        ensure_team_notebook_file(tn)
        return Response({"ok": True})


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def notebook_presence(request):
    """Report or list who is editing which cell. POST: { cell_id: string }."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team."}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "POST":
        cell_id = (request.data.get("cell_id") or "") if isinstance(request.data, dict) else ""
        if not isinstance(cell_id, str):
            cell_id = str(cell_id)[:64]
        else:
            cell_id = cell_id[:64]
        pres, _ = NotebookPresence.objects.update_or_create(
            user=request.user,
            team=team,
            defaults={"cell_id": cell_id},
        )
        return Response({"ok": True, "cell_id": pres.cell_id})

    # GET: return list of who is on which cell (only recent, e.g. last 60s)
    cutoff = timezone.now() - timedelta(seconds=60)
    presences = (
        NotebookPresence.objects.filter(team=team, last_seen__gte=cutoff)
        .select_related("user")
        .values("user__id", "user__username", "cell_id", "last_seen")
    )
    return Response({"presences": list(presences)})


def _acquire_run_lock():
    """Acquire a file lock so only one run at a time (free-tier EC2). Non-blocking: returns None if busy."""
    if fcntl is None or RUN_CELL_MAX_CONCURRENT < 1:
        return None
    os.makedirs(os.path.dirname(RUN_CELL_LOCK_FILE) or ".", exist_ok=True)
    lock_fd = os.open(RUN_CELL_LOCK_FILE, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return lock_fd
    except (BlockingIOError, OSError):
        os.close(lock_fd)
        return None
    except Exception:
        os.close(lock_fd)
        return None


def _release_run_lock(lock_fd):
    if lock_fd is None:
        return
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)
    except Exception:
        pass


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def run_cell(request):
    """Run participant notebook code on the server (EC2). DATASET_DIR is set so data loads without download."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team."}, status=status.HTTP_404_NOT_FOUND)
    code = (request.data.get("code") or "") if isinstance(request.data, dict) else ""
    if not isinstance(code, str):
        code = str(code)
    if len(code) > RUN_CELL_MAX_CODE_LEN:
        return Response(
            {"error": f"Code too long (max {RUN_CELL_MAX_CODE_LEN} chars).", "stdout": "", "stderr": ""},
            status=status.HTTP_400_BAD_REQUEST,
        )
    lock_fd = _acquire_run_lock()
    if lock_fd is None and fcntl is not None and RUN_CELL_MAX_CONCURRENT >= 1:
        return Response(
            {"error": "Server busy (another cell is running). Try again in a few seconds.", "stdout": "", "stderr": ""},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    dataset_dir = str(settings.DATASET_DIR)
    env = os.environ.copy()
    env["DATASET_DIR"] = dataset_dir
    env["PYTHONIOENCODING"] = "utf-8"
    fd, path = tempfile.mkstemp(suffix=".py", prefix="nb_run_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(code)
        python_exe = getattr(settings, "NOTEBOOK_PYTHON", "python")
        result = subprocess.run(
            [python_exe, path],
            env=env,
            capture_output=True,
            timeout=RUN_CELL_TIMEOUT,
            cwd=os.path.dirname(path),
            text=True,
            errors="replace",
        )
        stdout = (result.stdout or "")[:50_000]
        stderr = (result.stderr or "")[:50_000]
        return Response({
            "stdout": stdout,
            "stderr": stderr,
            "error": None,
            "returncode": result.returncode,
        })
    except subprocess.TimeoutExpired:
        return Response({
            "stdout": "",
            "stderr": "",
            "error": f"Execution timed out (max {RUN_CELL_TIMEOUT}s).",
            "returncode": -1,
        })
    except Exception as e:
        return Response({
            "stdout": "",
            "stderr": "",
            "error": str(e)[:500],
            "returncode": -1,
        })
    finally:
        _release_run_lock(lock_fd)
        try:
            os.unlink(path)
        except OSError:
            pass


def _team_zip_path(team_id, date_str):
    return os.path.join(settings.MEDIA_ROOT, "team_zips", date_str, f"team_{team_id}.zip")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def download_7pm_zip(request):
    """Download the 7 PM IST backup ZIP for the user's team (if generated)."""
    team = get_user_team(request.user)
    if not team:
        return Response({"detail": "No team."}, status=status.HTTP_404_NOT_FOUND)
    # Use IST date for "today" so 7 PM IST same day
    now_ist = timezone.now().astimezone(IST)
    date_str = now_ist.strftime("%Y-%m-%d")
    path = _team_zip_path(team.id, date_str)
    if not os.path.isfile(path):
        return Response(
            {"detail": "7 PM backup not yet available. It is generated at 7:00 PM IST."},
            status=status.HTTP_404_NOT_FOUND,
        )
    filename = f"datathon_backup_7pm_IST_{date_str}.zip"
    f = open(path, "rb")
    try:
        return FileResponse(f, as_attachment=True, filename=filename, content_type="application/zip")
    except Exception:
        f.close()
        raise
