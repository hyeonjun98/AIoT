import json, random, shutil
from pathlib import Path

# ✅ 너가 둔 폴더명 그대로
LABEL_ROOT = Path("02.라벨링데이터")
IMAGE_ROOT = Path("01.원천데이터")
OUT_ROOT = Path("dataset")

TRAIN_RATIO = 0.9
SEED = 42

# 클래스 맵(필요하면 invisible_signal도 켜기)
CLASS_MAP = {
    "vehicular_signal": 0,
    "pedestrian_signal": 1,
    # "invisible_signal": 2,
}

random.seed(SEED)


def ensure(p: Path):
    p.mkdir(parents=True, exist_ok=True)


def xyxy_to_yolo(x1, y1, x2, y2, w, h):
    x1, x2 = sorted([x1, x2])
    y1, y2 = sorted([y1, y2])
    bw = max(1.0, x2 - x1)
    bh = max(1.0, y2 - y1)
    cx = x1 + bw / 2
    cy = y1 + bh / 2
    return cx / w, cy / h, bw / w, bh / h


def main():
    ensure(OUT_ROOT / "images/train")
    ensure(OUT_ROOT / "images/val")
    ensure(OUT_ROOT / "labels/train")
    ensure(OUT_ROOT / "labels/val")

    pairs = []

    clip_dirs = sorted([p for p in LABEL_ROOT.glob("Clip_*") if p.is_dir()])
    if not clip_dirs:
        raise RuntimeError(
            "02.라벨링데이터 아래에 Clip_* 폴더가 없어. 폴더명/경로 확인!"
        )

    for clip in clip_dirs:
        label_dir = clip / "Camera" / "Camera_Front"
        if not label_dir.exists():
            continue

        for jf in label_dir.glob("*.json"):
            data = json.loads(jf.read_text(encoding="utf-8"))

            file_name = data.get("file_name") or data.get("image_name")
            if not file_name:
                continue

            # 원천데이터도 동일한 Clip 구조라고 가정
            img_path = IMAGE_ROOT / clip.name / "Camera" / "Camera_Front" / file_name
            if not img_path.exists():
                # 샘플이라 느려도 OK: 전체 검색으로 fallback
                hits = list(IMAGE_ROOT.rglob(file_name))
                if not hits:
                    continue
                img_path = hits[0]

            w, h = data["image_size"]  # [1920,1080]

            yolo_lines = []
            for obj in data.get("objects", []):
                cls = obj.get("class_name")
                if cls not in CLASS_MAP:
                    continue

                pts = obj.get("data", [])
                # bbox 2점([[x1,y1],[x2,y2]]) 형태 기대
                if not (isinstance(pts, list) and len(pts) == 2):
                    continue

                (x1, y1), (x2, y2) = pts[0], pts[1]
                cx, cy, bw, bh = xyxy_to_yolo(x1, y1, x2, y2, w, h)
                yolo_lines.append(
                    f"{CLASS_MAP[cls]} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"
                )

            pairs.append((img_path, yolo_lines))

    if not pairs:
        raise RuntimeError(
            "매칭된 (이미지,라벨) 쌍이 0개야. 파일명/폴더구조 확인 필요!"
        )

    random.shuffle(pairs)
    split = int(len(pairs) * TRAIN_RATIO)
    train_pairs = pairs[:split]
    val_pairs = pairs[split:] if pairs[split:] else pairs[: max(1, len(pairs) // 10)]

    def export(subset, split_name):
        for img_path, lines in subset:
            out_img = OUT_ROOT / f"images/{split_name}" / img_path.name
            out_txt = OUT_ROOT / f"labels/{split_name}" / (img_path.stem + ".txt")
            shutil.copy2(img_path, out_img)
            out_txt.write_text(
                "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
            )

    export(train_pairs, "train")
    export(val_pairs, "val")

    # data.yaml 생성
    names = {v: k for k, v in CLASS_MAP.items()}
    yaml_lines = [
        f"path: {OUT_ROOT.resolve().as_posix()}",
        "train: images/train",
        "val: images/val",
        "names:",
    ]
    for i in range(len(names)):
        yaml_lines.append(f"  {i}: {names[i]}")

    (OUT_ROOT / "data.yaml").write_text("\n".join(yaml_lines), encoding="utf-8")

    print("DONE")
    print("train:", len(train_pairs), "val:", len(val_pairs))
    print("data.yaml:", (OUT_ROOT / "data.yaml").resolve())


if __name__ == "__main__":
    main()
