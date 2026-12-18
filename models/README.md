# Detector model (Section 12.3)

| Field | Value |
|---|---|
| Model | **YOLOv8n** (nano) object detector |
| Source | Ultralytics release asset `v8.4.0`: `https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8n.pt` |
| Package | `ultralytics==8.4.246` |
| Training data | COCO 2017 (80 classes), pretrained by Ultralytics. No SafeCross-specific fine-tuning. |
| Classes used | `person` (COCO id 0) → pedestrian, `motorcycle` (COCO id 3) → two-wheeler. Optional: `bicycle` (id 1) mapped to two-wheeler via `detector.class_map`. |
| Inference settings | `conf=0.35`, `iou=0.5`, `imgsz=640`, `device=cpu` (see `config/settings.yaml`) |
| File | `models/yolov8n.pt`, 6,549,796 bytes |
| SHA-256 | `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36` |
| Licence | **AGPL-3.0** (Ultralytics). Fine for an open hackathon PoC. Commercial or closed deployment needs an Ultralytics Enterprise licence or a differently licensed model. |
| Measured speed | ~73-108 ms/frame on the team laptop CPU (see `docs/test_results.md`) |

## Download

The weights are **not committed** (size and licence). They download automatically on the first
YOLO run into `models/`. To fetch them in advance:

```powershell
python -c "from ultralytics.utils.downloads import attempt_download_asset; attempt_download_asset('models/yolov8n.pt')"
```

Then verify the checksum:

```powershell
Get-FileHash models\yolov8n.pt -Algorithm SHA256
```

## Known limitations

* COCO `motorcycle` covers motorcycles and scooters, but small or distant two-wheelers, heavy
  occlusion, night scenes and unusual viewpoints reduce recall. This has not yet been measured on
  footage of the target crossing (test T-02 is still open; see `docs/test_results.md`).
* A rider is also detected as a separate `person`. Riders are usually on the road, not in the
  waiting areas, so this rarely affects the pedestrian state. A person box that overlaps a
  motorcycle box is a candidate future filter.
* The model does not recognise faces or identities, and SafeCross stores no images.
* To try a larger model (better recall, slower), set `detector.model: models/yolov8s.pt`. It
  downloads automatically in the same way.
