"""Compute a documented 21-criterion review. Never infer scores from a page."""

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

GROUPS = (
    ("Визуал", 15),
    ("Поиск и выбор", 20),
    ("Объект", 20),
    ("Сохранённый выбор", 10),
    ("Целевое действие", 15),
    ("Доверие", 10),
    ("Удобство", 10),
)
FIELDS = ["id", "criterion", "score", "evidence"]
LABELS = (
    "Первый экран", "Фото и кадрирование", "Разнообразие",
    "Поиск", "Фильтры", "Навигация и возврат",
    "Галерея", "Ограничения", "Длительность или параметр",
    "Сохранение", "Сравнение", "Переход к оформлению",
    "Компактность", "Валидация", "Контекст",
    "Ответы на вопросы", "Доказательства", "Согласие",
    "Доступность на устройствах", "Язык и форматы", "Плавность",
)


def template(path):
    with path.open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(FIELDS)
        for key, label in enumerate(LABELS, 1):
            writer.writerow([key, label, "", ""])


def read(path):
    scores = {}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        if rows.fieldnames != FIELDS:
            raise ValueError(f"Expected CSV header {','.join(FIELDS)}")
        for r in rows:
            if None in r or None in r.values():
                raise ValueError(f"Malformed CSV row at line {rows.line_num}")
            key = int(r["id"])
            if key not in range(1, 22) or key in seen:
                raise ValueError(f"Invalid or duplicate criterion {key}")
            seen.add(key)
            if not r["criterion"].strip() or not r["evidence"].strip():
                raise ValueError(f"{key}: supply criterion and evidence or reason for omission")
            raw = r["score"].strip()
            if not raw:
                continue
            try:
                value = Decimal(raw.replace(",", "."))
            except InvalidOperation as error:
                raise ValueError(f"{key}: invalid score") from error
            if not value.is_finite() or value not in (Decimal(n) / 2 for n in range(21)):
                raise ValueError(f"{key}: expected 0 to 10 in steps of 0.5")
            scores[key] = value
    if len(seen) != 21:
        raise ValueError("Keep all 21 rows. Leave the score blank for untested criteria.")
    if not scores:
        raise ValueError("No tested criteria")
    return scores


def fmt(number):
    return str(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def report(scores):
    total = Decimal(0)
    weight = 0
    for i, (name, w) in enumerate(GROUPS):
        values = [scores[k] for k in range(i * 3 + 1, i * 3 + 4) if k in scores]
        total += sum(values) * w
        weight += len(values) * w
        avg = fmt(sum(values) / len(values)) if values else "—"
        print(f"{name} ({w}%): {avg} · {len(values)}/3")
    status = "Итог" if len(scores) == 21 else "Частично"
    print(f"{status}: {fmt(total / weight)}/10 · {len(scores)}/21 · "
          f"{fmt(Decimal(weight) / 3)}% веса")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--init", action="store_true", help="create a new CSV without overwriting")
    args = cli.parse_args()
    try:
        if args.init:
            template(args.file)
        else:
            report(read(args.file))
    except (ValueError, OSError, csv.Error) as exc:
        cli.error(str(exc))
