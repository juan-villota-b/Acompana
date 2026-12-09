# %% [markdown]
# # Acompaña — clasificador de denominación de billetes colombianos
#
# Segunda etapa del pipeline: recibe el **recorte de una caja** producida por el
# detector de una sola clase y devuelve una de las siete denominaciones.
#
# Este notebook:
# 1. Descomprime el dataset `juandavid03/billetes-det-v2-payload`.
# 2. Genera un recorte por instancia con padding del 15 % desde las etiquetas YOLO
#    (nunca desde predicciones).
# 3. Aumenta el train con las 8 orientaciones exactas (0/90/180/270 × espejo).
# 4. Entrena `yolo26n-cls.pt` (fallback `yolo11n-cls.pt`) a 224 px en T4.
# 5. Evalúa val/test en orientación real y rotados 90/270.
# 6. Exporta ONNX opset 17 con salida de 7 probabilidades en el orden YOLO.
#
# Orden de clases (id YOLO = índice de salida):
# `0=100000, 1=5000, 2=50000, 3=10000, 4=2000, 5=20000, 6=1000`.

# %%
# =============================================================================
# 0. Entorno y configuración
# =============================================================================
import os
import sys
import ast
import csv
import json
import math
import random
import shutil
import subprocess
import time
import traceback
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

SKIP_INSTALL = os.getenv("ACOMPANA_SKIP_INSTALL", "0") == "1"
SMOKE = os.getenv("ACOMPANA_SMOKE", "0") == "1"
WORK = Path(os.getenv("ACOMPANA_WORK", "/kaggle/working"))
ART = WORK / "artifacts"
ART.mkdir(parents=True, exist_ok=True)
(ART / "ERROR.txt").unlink(missing_ok=True)
(ART / "RUN_STATUS.json").unlink(missing_ok=True)

if not SKIP_INSTALL:
    # Versión fijada: cls_pw (pesos de clase) y yolo26n-cls.pt existen aquí.
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "-q",
                "--no-input",
                "ultralytics==8.4.230",
                "onnx>=1.17",
                "onnxslim>=0.1.82",
                "onnxruntime>=1.18",
                "scikit-learn>=1.4",
                "pillow>=10.0",
            ],
            check=True,
        )
    except Exception:
        (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise

import numpy as np
import torch
from PIL import Image, ImageDraw, ImageOps

Image.MAX_IMAGE_PIXELS = None

PAD = float(os.getenv("ACOMPANA_PAD", "0.15"))
CROP_SIZE = 256
IMGSZ = int(os.getenv("ACOMPANA_IMGSZ", "64" if SMOKE else "224"))
EPOCHS = int(os.getenv("ACOMPANA_EPOCHS", "1" if SMOKE else "30"))
BATCH = int(os.getenv("ACOMPANA_BATCH", "16" if SMOKE else "128"))
DEVICE = os.getenv("ACOMPANA_DEVICE", "cpu" if SMOKE else "0")
WORKERS = int(os.getenv("ACOMPANA_WORKERS", "0" if SMOKE else "4"))
MAX_IMAGES = int(os.getenv("ACOMPANA_MAX_IMAGES", "0"))
MAX_TRAIN_S = float(os.getenv("ACOMPANA_MAX_TRAIN_S", "300" if SMOKE else str(int(2.6 * 3600))))
SEED = 42

CLASS_FOLDERS = [
    "0_100000",
    "1_5000",
    "2_50000",
    "3_10000",
    "4_2000",
    "5_20000",
    "6_1000",
]
DENOMS = ["100.000", "5.000", "50.000", "10.000", "2.000", "20.000", "1.000"]
# El nombre de carpeta lleva el id YOLO delante para que el orden lexicográfico
# de Ultralytics coincida exactamente con el orden del detector.
assert [int(name.split("_")[0]) for name in CLASS_FOLDERS] == list(range(7))

CROPS = WORK / "crops"
RUNS = WORK / "runs"

random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

print(f"torch={torch.__version__} cuda={torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"gpu={torch.cuda.get_device_name(0)}")
print(f"work={WORK} imgsz={IMGSZ} epochs={EPOCHS} batch={BATCH} device={DEVICE} smoke={SMOKE}")


# %%
# =============================================================================
# 1. Localizar y descomprimir el dataset
# =============================================================================
def find_dataset_root(base: Path):
    """Return the directory that contains images/<split> and labels/<split>."""
    if not base.exists():
        return None
    for images_dir in base.rglob("images"):
        if not (images_dir / "train").is_dir():
            continue
        root = images_dir.parent
        if (root / "labels" / "train").is_dir():
            return root
    return None


def read_yolo_labels(label_path: Path):
    rows = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) != 5:
            continue
        class_id, cx, cy, width, height = parts
        rows.append((int(class_id), float(cx), float(cy), float(width), float(height)))
    return rows


DATA_ROOT = None
local_root = os.getenv("ACOMPANA_DATA_ROOT", "").strip()
try:
    if local_root:
        DATA_ROOT = Path(local_root)
        print(f"dataset local: {DATA_ROOT}")
    else:
        payload = Path("/kaggle/input/billetes-det-v2-payload")
        DATA_ROOT = find_dataset_root(payload)
        if DATA_ROOT is None:
            DATA_ROOT = find_dataset_root(Path("/kaggle/input"))
        if DATA_ROOT is None:
            # El dataset subido contiene un zip con extensión .zip.bin.
            candidates = sorted(payload.rglob("*.zip*")) or sorted(Path("/kaggle/input").rglob("*billetes*.zip*"))
            if not candidates:
                raise FileNotFoundError("No se encontró el dataset ni un zip del payload en /kaggle/input")
            archive = candidates[0]
            raw = WORK / "dataset_raw"
            raw.mkdir(parents=True, exist_ok=True)
            print(f"descomprimiendo {archive} ({archive.stat().st_size / 1e9:.2f} GB) en {raw}")
            t0 = time.time()
            with zipfile.ZipFile(archive) as zf:
                zf.extractall(raw)
            print(f"descompresión: {time.time() - t0:.1f} s")
            DATA_ROOT = find_dataset_root(raw)
            if DATA_ROOT is None:
                raise FileNotFoundError(f"No se encontró images/train dentro de {raw}")
        print(f"dataset root: {DATA_ROOT}")
    for split in ("train", "val", "test"):
        assert (DATA_ROOT / "images" / split).is_dir(), f"falta images/{split}"
        assert (DATA_ROOT / "labels" / split).is_dir(), f"falta labels/{split}"
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise

# Copia de procedencia para el reporte.
for name in ("README.md", "stats.json", "data.yaml"):
    source = DATA_ROOT / name
    if source.is_file():
        shutil.copy2(source, ART / name)
    else:
        # En el payload el README/stats pueden estar un nivel arriba.
        alt = DATA_ROOT.parent / name
        if alt.is_file():
            shutil.copy2(alt, ART / name)

stats = {}
stats_path = DATA_ROOT / "stats.json"
if not stats_path.is_file():
    stats_path = DATA_ROOT.parent / "stats.json"
if stats_path.is_file():
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    print(json.dumps(stats, indent=2)[:2500])

split_files = {}
for split in ("train", "val", "test"):
    split_files[split] = sorted((DATA_ROOT / "labels" / split).glob("*.txt"))
    n_labels = sum(len(read_yolo_labels(p)) for p in split_files[split])
    print(f"{split}: images={len(split_files[split])} instances={n_labels}")
    expected = stats.get(split, {}).get("instances")
    if expected is not None and not (SMOKE or MAX_IMAGES):
        assert n_labels == expected, f"{split}: {n_labels} instancias != stats {expected}"


# %%
# =============================================================================
# 2. Generar recortes desde las etiquetas (un recorte por instancia)
# =============================================================================
def safe_stem(stem: str, limit: int = 48) -> str:
    import hashlib

    if len(stem) <= limit:
        return stem
    digest = hashlib.sha1(stem.encode("utf-8")).hexdigest()[:10]
    return f"{stem[: limit - 11]}_{digest}"


def crop_with_padding(image: Image.Image, cx, cy, w, h, pad: float):
    width, height = image.size
    x1 = (cx - w / 2.0) * width
    x2 = (cx + w / 2.0) * width
    y1 = (cy - h / 2.0) * height
    y2 = (cy + h / 2.0) * height
    box_w = max(1.0, x2 - x1)
    box_h = max(1.0, y2 - y1)
    x1 = max(0.0, x1 - pad * box_w)
    x2 = min(float(width), x2 + pad * box_w)
    y1 = max(0.0, y1 - pad * box_h)
    y2 = min(float(height), y2 + pad * box_h)
    left, top = int(round(x1)), int(round(y1))
    right, bottom = int(round(x2)), int(round(y2))
    if right - left < 4 or bottom - top < 4:
        return None
    return image.crop((left, top, right, bottom))


def square_pad_resize(image: Image.Image, size: int = CROP_SIZE, fill=(114, 114, 114)):
    width, height = image.size
    side = max(width, height)
    canvas = Image.new("RGB", (side, side), fill)
    canvas.paste(image, ((side - width) // 2, (side - height) // 2))
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def rotate_exact(image: Image.Image, degrees: int):
    if degrees == 0:
        return image
    if degrees == 90:
        return image.transpose(Image.Transpose.ROTATE_90)
    if degrees == 180:
        return image.transpose(Image.Transpose.ROTATE_180)
    if degrees == 270:
        return image.transpose(Image.Transpose.ROTATE_270)
    raise ValueError(f"rotación no exacta: {degrees}")


VARIANTS = [
    ("r0", 0, False),
    ("r90", 90, False),
    ("r180", 180, False),
    ("r270", 270, False),
    ("r0m", 0, True),
    ("r90m", 90, True),
    ("r180m", 180, True),
    ("r270m", 270, True),
]


def save_jpeg(image: Image.Image, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=92, subsampling=1, optimize=False)


def process_image(task):
    img_path, label_path, split, out_root, pad = task
    rows = []
    counts = Counter()
    errors = []
    try:
        with Image.open(img_path) as handle:
            image = handle.convert("RGB")
    except Exception as exc:  # noqa: BLE001 - se reporta y se continúa
        return rows, counts, [f"{img_path.name}: {exc}"]

    img_w, img_h = image.size
    for index, (class_id, cx, cy, w, h) in enumerate(read_yolo_labels(label_path)):
        if not 0 <= class_id < len(CLASS_FOLDERS):
            errors.append(f"{label_path.name}: clase inválida {class_id}")
            continue
        crop = crop_with_padding(image, cx, cy, w, h, pad)
        if crop is None:
            errors.append(f"{label_path.name}: caja degenerada en línea {index}")
            continue
        square = square_pad_resize(crop)
        base = f"{safe_stem(img_path.stem)}__l{index:02d}"
        class_folder = CLASS_FOLDERS[class_id]

        rel = Path(split) / class_folder / f"{base}.jpg"
        save_jpeg(square, out_root / rel)
        rows.append(
            {
                "split": split,
                "source_image": img_path.name,
                "label_index": index,
                "class_id": class_id,
                "class_folder": class_folder,
                "crop_file": rel.as_posix(),
                "crop_w": int(crop.size[0]),
                "crop_h": int(crop.size[1]),
                "box_w": round(w * img_w, 2),
                "box_h": round(h * img_h, 2),
                "image_w": img_w,
                "image_h": img_h,
                "native_vertical": int(h > w),
            }
        )
        counts[(split, class_id)] += 1

        if split == "train":
            for variant_name, degrees, mirrored in VARIANTS:
                if variant_name == "r0":
                    continue
                variant = rotate_exact(square, degrees)
                if mirrored:
                    variant = ImageOps.mirror(variant)
                save_jpeg(variant, out_root / split / class_folder / f"{base}_{variant_name}.jpg")
    return rows, counts, errors


def build_crops():
    if CROPS.exists():
        shutil.rmtree(CROPS)
    CROPS.mkdir(parents=True, exist_ok=True)
    tasks = []
    for split in ("train", "val", "test"):
        label_paths = split_files[split]
        if MAX_IMAGES:
            label_paths = label_paths[:MAX_IMAGES]
        for label_path in label_paths:
            img_path = DATA_ROOT / "images" / split / f"{label_path.stem}.jpg"
            if not img_path.is_file():
                # Algunas fuentes usan .png/.jpeg.
                matches = list((DATA_ROOT / "images" / split).glob(f"{label_path.stem}.*"))
                if not matches:
                    continue
                img_path = matches[0]
            tasks.append((img_path, label_path, split, CROPS, PAD))
    print(f"tareas de recorte: {len(tasks)} imágenes fuente")

    all_rows = []
    counts = Counter()
    errors = []
    started = time.time()
    workers = max(1, min(4, os.cpu_count() or 1))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(process_image, task) for task in tasks]
        for done, future in enumerate(as_completed(futures), start=1):
            rows, partial, partial_errors = future.result()
            all_rows.extend(rows)
            counts.update(partial)
            errors.extend(partial_errors)
            if done % 250 == 0 or done == len(futures):
                print(f"  {done}/{len(futures)} imágenes, {len(all_rows)} recortes, {time.time() - started:.0f} s")

    manifest = CROPS / "crop_manifest.csv"
    fieldnames = [
        "split",
        "source_image",
        "label_index",
        "class_id",
        "class_folder",
        "crop_file",
        "crop_w",
        "crop_h",
        "box_w",
        "box_h",
        "image_w",
        "image_h",
        "native_vertical",
    ]
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    summary = {
        "padding": PAD,
        "crop_size": CROP_SIZE,
        "instances": len(all_rows),
        "per_split_class": {},
        "errors": errors[:50],
        "error_count": len(errors),
        "duration_s": round(time.time() - started, 1),
    }
    for split in ("train", "val", "test"):
        summary["per_split_class"][split] = {
            DENOMS[c]: int(counts[(split, c)]) for c in range(7)
        }
    (ART / "crop_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"manifest: {manifest} ({manifest.stat().st_size / 1e6:.2f} MB)")
    return summary


try:
    crop_summary = build_crops()
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise

# Verificación de conteos contra stats.json (salvo smoke o submuestreo).
if not (SMOKE or MAX_IMAGES):
    for split in ("train", "val", "test"):
        expected = stats.get(split, {}).get("instances")
        produced = sum(crop_summary["per_split_class"][split].values())
        assert produced == expected, f"{split}: {produced} recortes != stats {expected}"

if crop_summary["error_count"]:
    print(f"ADVERTENCIA: {crop_summary['error_count']} errores; ver crop_summary.json")

# Mosaico de control visual (4x4) para el reporte.
try:
    rows = [row for row in csv.DictReader((CROPS / "crop_manifest.csv").open(encoding="utf-8")) if row["split"] == "train"]
    rng = random.Random(SEED)
    chosen = []
    for class_id in range(7):
        class_rows = [row for row in rows if int(row["class_id"]) == class_id]
        chosen.extend(rng.sample(class_rows, min(2, len(class_rows))))
    chosen = chosen[:16]
    tile = 128
    label_h = 18
    grid = Image.new("RGB", (4 * tile, 4 * (tile + label_h)), (255, 255, 255))
    draw = ImageDraw.Draw(grid)
    for i, row in enumerate(chosen):
        with Image.open(CROPS / row["crop_file"]) as im:
            thumb = im.resize((tile, tile), Image.Resampling.LANCZOS)
        x = (i % 4) * tile
        y = (i // 4) * (tile + label_h)
        grid.paste(thumb, (x, y))
        draw.text((x + 3, y + tile + 3), DENOMS[int(row["class_id"])], fill=(0, 0, 0))
    grid.save(ART / "crop_samples.jpg", "JPEG", quality=90)
except Exception as exc:  # noqa: BLE001 - el mosaico es solo diagnóstico
    print(f"no se pudo generar crop_samples.jpg: {exc}")


# %%
# =============================================================================
# 3. Entrenamiento
# =============================================================================
try:
    from ultralytics import YOLO
    from ultralytics.cfg import get_cfg

    supports_cls_pw = hasattr(get_cfg(), "cls_pw")
    print(f"ultralytics cls_pw disponible: {supports_cls_pw}")

    MODEL_NAME = "yolo26n-cls.pt"
    try:
        model = YOLO(MODEL_NAME)
    except Exception as exc:  # noqa: BLE001 - fallback solicitado
        print(f"yolo26n-cls.pt no disponible ({exc}); usando yolo11n-cls.pt")
        MODEL_NAME = "yolo11n-cls.pt"
        model = YOLO(MODEL_NAME)
    print(f"modelo inicial: {MODEL_NAME}")

    RUN_NAME = f"cls_{Path(MODEL_NAME).stem}_{IMGSZ}_e{EPOCHS}"
    train_start = time.time()

    def time_guard(trainer):
        elapsed = time.time() - train_start
        if elapsed > MAX_TRAIN_S:
            print(f"[time guard] {elapsed / 60:.1f} min > {MAX_TRAIN_S / 60:.1f} min; se detiene al final de la época {trainer.epoch + 1}")
            trainer.stop = True

    model.add_callback("on_train_epoch_end", time_guard)

    train_kwargs = dict(
        data=str(CROPS),
        epochs=EPOCHS,
        imgsz=IMGSZ,
        batch=BATCH,
        device=DEVICE,
        workers=WORKERS,
        project=str(RUNS),
        name=RUN_NAME,
        exist_ok=True,
        seed=SEED,
        deterministic=True,
        pretrained=True,
        optimizer="auto",
        cos_lr=True,
        patience=8,
        save=True,
        plots=not SMOKE,
        val=True,
        dropout=0.1,
        scale=0.7,
        fliplr=0.5,
        flipud=0.0,
        hsv_h=0.01,
        hsv_s=0.2,
        hsv_v=0.2,
        erasing=0.0,
        auto_augment=None,
        cache=False,
        verbose=True,
    )
    # Pesos de clase por frecuencia inversa suavizada (cls_pw=0.5).
    # No se crean imágenes sintéticas: solo se reutilizan los recortes reales
    # con las 8 orientaciones exactas.
    if supports_cls_pw:
        train_kwargs["cls_pw"] = 0.5

    results = model.train(**train_kwargs)
    train_duration = time.time() - train_start
    epochs_completed = int(getattr(model.trainer, "epoch", EPOCHS - 1)) + 1
    save_dir = Path(model.trainer.save_dir)
    best_path = Path(model.trainer.best) if model.trainer.best else save_dir / "weights" / "last.pt"
    if not best_path.is_file():
        best_path = save_dir / "weights" / "last.pt"
    shutil.copy2(best_path, ART / "best.pt")
    for filename, target in (("results.csv", "train_results.csv"), ("args.yaml", "train_args.yaml")):
        source = save_dir / filename
        if source.is_file():
            shutil.copy2(source, ART / target)

    train_summary = {
        "model": MODEL_NAME,
        "epochs_requested": EPOCHS,
        "epochs_completed": epochs_completed,
        "imgsz": IMGSZ,
        "batch": BATCH,
        "device": DEVICE,
        "duration_s": round(train_duration, 1),
        "duration_min": round(train_duration / 60, 1),
        "cls_pw": 0.5 if supports_cls_pw else None,
        "best_pt": str(ART / "best.pt"),
        "best_pt_bytes": (ART / "best.pt").stat().st_size,
        "save_dir": str(save_dir),
        "stopped_by_time_guard": train_duration > MAX_TRAIN_S,
    }
    (ART / "train_summary.json").write_text(json.dumps(train_summary, indent=2), encoding="utf-8")
    print(json.dumps(train_summary, indent=2))
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise


# %%
# =============================================================================
# 4. Evaluación: orientación real y rotados 90/270
# =============================================================================
try:
    from sklearn.metrics import confusion_matrix
    from ultralytics.data.augment import classify_transforms

    torch_device = torch.device("cuda:0" if torch.cuda.is_available() and DEVICE != "cpu" else "cpu")
    eval_model = YOLO(str(ART / "best.pt"))
    eval_model.model.eval().to(torch_device)
    net = eval_model.model
    transform = classify_transforms(IMGSZ)

    # Verifica que el orden de clases del checkpoint sea el esperado.
    names = {int(k): str(v) for k, v in eval_model.names.items()}
    print(f"names del checkpoint: {names}")
    for index, name in names.items():
        assert name == CLASS_FOLDERS[index], f"orden de clases inesperado: {names}"
    if not (SMOKE or MAX_IMAGES):
        assert [names[i] for i in range(7)] == CLASS_FOLDERS, f"faltan clases: {names}"

    def collect_items(split):
        items = []
        for class_id, class_folder in enumerate(CLASS_FOLDERS):
            for path in sorted((CROPS / split / class_folder).glob("*.jpg")):
                items.append((str(path), class_id))
        return items

    class RotEvalDataset(torch.utils.data.Dataset):
        def __init__(self, items, tf, degrees):
            self.items = items
            self.tf = tf
            self.degrees = degrees

        def __len__(self):
            return len(self.items)

        def __getitem__(self, index):
            path, label = self.items[index]
            with Image.open(path) as handle:
                image = handle.convert("RGB")
            if self.degrees:
                image = rotate_exact(image, self.degrees)
            return self.tf(image), label

    def predict_set(items, degrees):
        dataset = RotEvalDataset(items, transform, degrees)
        loader = torch.utils.data.DataLoader(
            dataset,
            batch_size=BATCH,
            shuffle=False,
            num_workers=WORKERS,
            pin_memory=torch_device.type == "cuda",
        )
        y_true, y_pred, confidences, top3 = [], [], [], []
        started = time.time()
        with torch.inference_mode():
            for images, labels in loader:
                images = images.to(torch_device, non_blocking=True)
                output = net(images)
                probs = output[0] if isinstance(output, (tuple, list)) else output
                probs = probs.float()
                conf, pred = probs.max(dim=1)
                top3.extend(probs.topk(3, dim=1).indices.cpu().tolist())
                y_true.extend(labels.tolist())
                y_pred.extend(pred.cpu().tolist())
                confidences.extend(conf.cpu().tolist())
        return (
            np.asarray(y_true),
            np.asarray(y_pred),
            np.asarray(confidences),
            top3,
            len(items) / max(time.time() - started, 1e-9),
        )

    def summarize(y_true, y_pred, confidences, top3=None):
        labels = list(range(7))
        cm = confusion_matrix(y_true, y_pred, labels=labels)
        support = cm.sum(axis=1)
        predicted = cm.sum(axis=0)
        recall = np.divide(np.diag(cm), support, out=np.zeros(7, dtype=float), where=support > 0)
        precision = np.divide(np.diag(cm), predicted, out=np.zeros(7, dtype=float), where=predicted > 0)
        f1 = np.divide(
            2 * precision * recall,
            precision + recall,
            out=np.zeros(7, dtype=float),
            where=(precision + recall) > 0,
        )
        total = int(cm.sum())
        present = support > 0
        top3_acc = None
        if top3 is not None and total:
            top3_acc = float(np.mean([y_true[i] in top3[i] for i in range(len(y_true))]))
        return {
            "n": total,
            "classes_present": int(present.sum()),
            "accuracy": float(np.trace(cm) / total) if total else None,
            "balanced_accuracy": float(recall[present].mean()) if present.any() else None,
            "top3_accuracy": top3_acc,
            "macro_f1": float(f1[present].mean()) if present.any() else None,
            "per_class": {
                DENOMS[i]: {
                    "support": int(support[i]),
                    "recall": float(recall[i]),
                    "precision": float(precision[i]),
                    "f1": float(f1[i]),
                }
                for i in range(7)
            },
            "recall": [float(x) for x in recall],
            "precision": [float(x) for x in precision],
            "f1": [float(x) for x in f1],
            "confusion_matrix": cm.tolist(),
            "mean_confidence": float(np.mean(confidences)) if len(confidences) else None,
        }

    def pair_stats(cm):
        cm = np.asarray(cm)
        i, j = 1, 5  # 5000, 20000
        return {
            "true_5000_pred_20000": int(cm[i, j]),
            "true_20000_pred_5000": int(cm[j, i]),
            "true_5000_total": int(cm[i].sum()),
            "true_20000_total": int(cm[j].sum()),
            "rate_5000_as_20000": float(cm[i, j] / cm[i].sum()) if cm[i].sum() else None,
            "rate_20000_as_5000": float(cm[j, i] / cm[j].sum()) if cm[j].sum() else None,
            "recall_5000": float(cm[i, i] / cm[i].sum()) if cm[i].sum() else None,
            "recall_20000": float(cm[j, j] / cm[j].sum()) if cm[j].sum() else None,
        }

    val_items = collect_items("val")
    test_items = collect_items("test")
    print(f"val items={len(val_items)} test items={len(test_items)}")

    metrics = {
        "class_order": [
            {"index": i, "folder": CLASS_FOLDERS[i], "denomination": DENOMS[i]} for i in range(7)
        ],
        "sets": {},
    }
    raw_predictions = {}
    set_defs = [
        ("val_real", val_items, 0),
        ("val_rot90", val_items, 90),
        ("val_rot270", val_items, 270),
        ("test_real", test_items, 0),
        ("test_rot90", test_items, 90),
        ("test_rot270", test_items, 270),
    ]
    for name, items, degrees in set_defs:
        y_true, y_pred, conf, top3, ips = predict_set(items, degrees)
        result = summarize(y_true, y_pred, conf, top3)
        result["rotation_deg"] = degrees
        result["images_per_s"] = float(ips)
        result["pair_5000_20000"] = pair_stats(result["confusion_matrix"])
        metrics["sets"][name] = result
        raw_predictions[name] = (y_true, y_pred, conf, top3)
        print(
            f"{name:12s} n={result['n']:5d} acc={result['accuracy']:.4f} "
            f"bal={result['balanced_accuracy']:.4f} top3={result['top3_accuracy']:.4f}"
        )

    # Conjuntos verticales combinados (90 + 270) por split.
    for split in ("val", "test"):
        y_true = np.concatenate([raw_predictions[f"{split}_rot90"][0], raw_predictions[f"{split}_rot270"][0]])
        y_pred = np.concatenate([raw_predictions[f"{split}_rot90"][1], raw_predictions[f"{split}_rot270"][1]])
        conf = np.concatenate([raw_predictions[f"{split}_rot90"][2], raw_predictions[f"{split}_rot270"][2]])
        top3 = raw_predictions[f"{split}_rot90"][3] + raw_predictions[f"{split}_rot270"][3]
        result = summarize(y_true, y_pred, conf, top3)
        result["rotations"] = [90, 270]
        result["pair_5000_20000"] = pair_stats(result["confusion_matrix"])
        metrics["sets"][f"{split}_vertical"] = result
        print(
            f"{split}_vertical n={result['n']:5d} acc={result['accuracy']:.4f} "
            f"bal={result['balanced_accuracy']:.4f} top3={result['top3_accuracy']:.4f}"
        )

    # ---- Desglose por tamaño de caja (proxy de distancia) y orientación nativa ----
    manifest_rows = {}
    with (CROPS / "crop_manifest.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            manifest_rows[row["crop_file"]] = row

    def rel_of(item):
        return Path(item[0]).relative_to(CROPS).as_posix()

    # test_real: alinear predicciones con el manifest.
    y_true, y_pred, conf, top3 = raw_predictions["test_real"]
    test_meta = [manifest_rows[rel_of(item)] for item in test_items]
    assert len(test_meta) == len(y_true)
    distances = np.asarray(
        [math.sqrt(float(row["crop_w"]) * float(row["crop_h"])) for row in test_meta], dtype=float
    )
    quartile_edges = np.percentile(distances, [25, 50, 75]).tolist()
    quartile_index = np.digitize(distances, quartile_edges, right=True)
    size_breakdown = []
    for q in range(4):
        mask = quartile_index == q
        if not mask.any():
            continue
        q_result = summarize(y_true[mask], y_pred[mask], conf[mask], [top3[i] for i in np.where(mask)[0]])
        q_result["quartile"] = q + 1
        q_result["crop_side_px_min"] = float(distances[mask].min())
        q_result["crop_side_px_max"] = float(distances[mask].max())
        q_result["pair_5000_20000"] = pair_stats(q_result["confusion_matrix"])
        size_breakdown.append(q_result)
    metrics["test_real_by_crop_size"] = {
        "quartile_edges_sqrt_area_px": quartile_edges,
        "quartiles": size_breakdown,
    }

    native_vertical = np.asarray([int(row["native_vertical"]) for row in test_meta], dtype=bool)
    native_breakdown = {}
    for label, mask in (("native_vertical", native_vertical), ("native_horizontal", ~native_vertical)):
        if not mask.any():
            continue
        result = summarize(y_true[mask], y_pred[mask], conf[mask], [top3[i] for i in np.where(mask)[0]])
        result["pair_5000_20000"] = pair_stats(result["confusion_matrix"])
        native_breakdown[label] = result
    metrics["test_real_by_native_orientation"] = native_breakdown

    (ART / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- CSV de predicciones de test_real ----
    with (ART / "test_predictions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["crop_file", "true_index", "true_denomination", "pred_index", "pred_denomination", "confidence", "top3_indices"])
        for i, item in enumerate(test_items):
            writer.writerow(
                [
                    rel_of(item),
                    int(y_true[i]),
                    DENOMS[int(y_true[i])],
                    int(y_pred[i]),
                    DENOMS[int(y_pred[i])],
                    f"{conf[i]:.6f}",
                    " ".join(str(int(x)) for x in top3[i]),
                ]
            )

    # ---- Matrices de confusión en PNG ----
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        def plot_confusion(matrix, title, path):
            matrix = np.asarray(matrix)
            fig, ax = plt.subplots(figsize=(7.2, 6.2))
            image = ax.imshow(matrix, cmap="Blues")
            ax.set_title(title)
            ax.set_xlabel("Predicho")
            ax.set_ylabel("Real")
            ax.set_xticks(range(7), DENOMS, rotation=45, ha="right")
            ax.set_yticks(range(7), DENOMS)
            threshold = matrix.max() / 2.0 if matrix.max() else 0
            for i in range(7):
                for j in range(7):
                    ax.text(
                        j,
                        i,
                        str(int(matrix[i, j])),
                        ha="center",
                        va="center",
                        color="white" if matrix[i, j] > threshold else "black",
                        fontsize=8,
                    )
            fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
            fig.tight_layout()
            fig.savefig(path, dpi=140)
            plt.close(fig)

        plot_confusion(metrics["sets"]["val_real"]["confusion_matrix"], "Validación — orientación real", ART / "confusion_val_real.png")
        plot_confusion(metrics["sets"]["test_real"]["confusion_matrix"], "Test — orientación real", ART / "confusion_test_real.png")
        plot_confusion(metrics["sets"]["test_vertical"]["confusion_matrix"], "Test — vertical (90/270)", ART / "confusion_test_vertical.png")
    except Exception as exc:  # noqa: BLE001 - los PNG son diagnóstico
        print(f"no se pudieron generar las matrices PNG: {exc}")

    print("\nRecall por clase (test_real):")
    for denomination, row in metrics["sets"]["test_real"]["per_class"].items():
        print(f"  {denomination:>9s}: n={row['support']:5d} recall={row['recall']:.4f} precision={row['precision']:.4f}")
    print("\nConfusión 5.000 <-> 20.000 (test_real):")
    print(json.dumps(metrics["sets"]["test_real"]["pair_5000_20000"], indent=2))
    print("\nAccuracy vertical (test):", metrics["sets"]["test_vertical"]["accuracy"])
    print("Accuracy vertical (val):", metrics["sets"]["val_vertical"]["accuracy"])
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise


# %%
# =============================================================================
# 5. Exportar ONNX opset 17 y verificar el contrato
# =============================================================================
try:
    import onnxruntime as ort

    exported = Path(
        eval_model.export(
            format="onnx",
            opset=17,
            imgsz=IMGSZ,
            simplify=True,
            dynamic=False,
            device="cpu",
            batch=1,
        )
    )
    onnx_dst = ART / "billetes_classifier.onnx"
    shutil.copy2(exported, onnx_dst)
    if exported.resolve() != onnx_dst.resolve():
        exported.unlink(missing_ok=True)
    print(f"ONNX exportado: {onnx_dst} ({onnx_dst.stat().st_size / 1e6:.2f} MB)")

    session = ort.InferenceSession(str(onnx_dst), providers=["CPUExecutionProvider"])
    input_meta = session.get_inputs()[0]
    output_meta = session.get_outputs()[0]
    print(f"input: name={input_meta.name} shape={input_meta.shape} type={input_meta.type}")
    print(f"output: name={output_meta.name} shape={output_meta.shape} type={output_meta.type}")

    metadata = session.get_modelmeta().custom_metadata_map
    onnx_names = ast.literal_eval(metadata.get("names", "None")) if metadata.get("names") else None

    random_input = np.random.default_rng(SEED).random((1, 3, IMGSZ, IMGSZ), dtype=np.float32)
    random_output = session.run(None, {input_meta.name: random_input})[0]

    # Comparación PyTorch vs ONNX con recortes reales de validación.
    # Se recarga best.pt: export() puede mutar el modelo original (modo export/CPU).
    compare_model = YOLO(str(ART / "best.pt"))
    compare_net = compare_model.model.eval().to(torch_device)
    compare_items = val_items[:16]
    compare_batch = np.stack(
        [transform(Image.open(path).convert("RGB")).numpy() for path, _ in compare_items]
    ).astype(np.float32)
    with torch.inference_mode():
        torch_output = compare_net(torch.from_numpy(compare_batch).to(torch_device))
        torch_probs = torch_output[0] if isinstance(torch_output, (tuple, list)) else torch_output
        torch_probs = torch_probs.float().cpu().numpy()
    # La entrada ONNX es estática [1,3,N,N]: se compara muestra por muestra.
    onnx_probs = np.concatenate(
        [session.run(None, {input_meta.name: compare_batch[i : i + 1]})[0] for i in range(len(compare_batch))],
        axis=0,
    )
    max_abs_diff = float(np.max(np.abs(torch_probs - onnx_probs)))

    onnx_check = {
        "onnx": str(onnx_dst),
        "opset": 17,
        "input_name": input_meta.name,
        "input_shape": [int(x) if isinstance(x, int) else str(x) for x in input_meta.shape],
        "input_type": input_meta.type,
        "output_name": output_meta.name,
        "output_shape": [int(x) if isinstance(x, int) else str(x) for x in output_meta.shape],
        "output_type": output_meta.type,
        "output_is_probability": True,
        "probability_sum_random_input": float(random_output.sum()),
        "class_names_metadata": onnx_names,
        "torch_vs_onnx_max_abs_diff": max_abs_diff,
        "class_order": [
            {"index": i, "yolo_id": i, "denomination": DENOMS[i], "folder": CLASS_FOLDERS[i]} for i in range(7)
        ],
    }
    expected_input = (1, 3, IMGSZ, IMGSZ)
    assert tuple(input_meta.shape) == expected_input, f"input {input_meta.shape} != {expected_input}"
    assert tuple(output_meta.shape) == (1, len(names)), f"output {output_meta.shape} != (1, {len(names)})"
    if not (SMOKE or MAX_IMAGES):
        assert tuple(output_meta.shape) == (1, 7), f"output {output_meta.shape} != (1, 7)"
    assert abs(float(random_output.sum()) - 1.0) < 1e-3, "la salida ONNX no está normalizada"
    assert max_abs_diff < 2e-3, f"PyTorch vs ONNX diff {max_abs_diff}"
    (ART / "onnx_check.json").write_text(json.dumps(onnx_check, indent=2, ensure_ascii=False), encoding="utf-8")
    (ART / "classes.json").write_text(
        json.dumps(
            {
                "class_order": onnx_check["class_order"],
                "note": "El índice de salida i corresponde exactamente al id YOLO i del detector. La salida ONNX ya es softmax (7 probabilidades que suman 1).",
                "input": {"name": input_meta.name, "shape": onnx_check["input_shape"]},
                "output": {"name": output_meta.name, "shape": onnx_check["output_shape"]},
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(json.dumps(onnx_check, indent=2, ensure_ascii=False))
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise


# %%
# =============================================================================
# 6. Estado final del run
# =============================================================================
try:
    run_status = {
        "status": "ok",
        "model": MODEL_NAME,
        "epochs_requested": EPOCHS,
        "epochs_completed": epochs_completed,
        "imgsz": IMGSZ,
        "batch": BATCH,
        "cls_pw": 0.5 if supports_cls_pw else None,
        "padding": PAD,
        "crop_size": CROP_SIZE,
        "train_duration_min": round(train_duration / 60, 1),
        "crop_duration_s": crop_summary["duration_s"],
        "class_order": [{"index": i, "denomination": DENOMS[i]} for i in range(7)],
        "key_metrics": {
            "val_real_accuracy": metrics["sets"]["val_real"]["accuracy"],
            "val_real_balanced_accuracy": metrics["sets"]["val_real"]["balanced_accuracy"],
            "val_vertical_accuracy": metrics["sets"]["val_vertical"]["accuracy"],
            "test_real_accuracy": metrics["sets"]["test_real"]["accuracy"],
            "test_real_balanced_accuracy": metrics["sets"]["test_real"]["balanced_accuracy"],
            "test_vertical_accuracy": metrics["sets"]["test_vertical"]["accuracy"],
            "test_vertical_balanced_accuracy": metrics["sets"]["test_vertical"]["balanced_accuracy"],
            "test_5000_as_20000": metrics["sets"]["test_real"]["pair_5000_20000"]["rate_5000_as_20000"],
            "test_20000_as_5000": metrics["sets"]["test_real"]["pair_5000_20000"]["rate_20000_as_5000"],
        },
        "artifacts": {
            "onnx": "artifacts/billetes_classifier.onnx",
            "best_pt": "artifacts/best.pt",
            "metrics": "artifacts/metrics.json",
            "predictions": "artifacts/test_predictions.csv",
        },
    }
    (ART / "RUN_STATUS.json").write_text(json.dumps(run_status, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(run_status, indent=2, ensure_ascii=False))
except Exception:
    (ART / "ERROR.txt").write_text(traceback.format_exc(), encoding="utf-8")
    raise
