import os
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils.timezone import now


@csrf_exempt
def upload_segment(request):
    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "POST only"}, status=405)

    f = request.FILES.get("file")
    device_id = request.POST.get("device_id", "unknown")
    created_ts = request.POST.get("created_ts", "")
    last_light_state = request.POST.get("last_light_state", "")
    is_stop = request.POST.get("is_stop", "")

    if not f:
        return JsonResponse({"ok": False, "error": "file is required"}, status=400)

    out_dir = os.path.join(settings.MEDIA_ROOT, "segments", device_id)
    os.makedirs(out_dir, exist_ok=True)

    filename = f"{now().strftime('%Y%m%d_%H%M%S')}_{f.name}"
    path = os.path.join(out_dir, filename)

    with open(path, "wb") as w:
        for chunk in f.chunks():
            w.write(chunk)

    return JsonResponse(
        {
            "ok": True,
            "saved": f"segments/{device_id}/{filename}",
            "meta": {
                "device_id": device_id,
                "created_ts": created_ts,
                "last_light_state": last_light_state,
                "is_stop": is_stop,
            },
        }
    )
