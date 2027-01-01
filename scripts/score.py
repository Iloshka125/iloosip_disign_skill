"""Calculate documented design reviews from CSV. No network or third-party packages."""

import argparse
import csv
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

FIELDS = ["id", "criterion", "status", "score", "priority", "evidence", "check"]
RUBRIC = Path(__file__).resolve().parents[1] / "references" / "criteria.md"
# Existing 120-row reviews retain the exact question used during their audit.
PRIOR_CHECKS = {
    "15.3": "В коротком окне, с системными панелями, вырезами и открытой клавиатурой видны ввод и способ завершить действие?",
    "17.4": "После смены содержимого дальнейший скролл работает сразу, якорь достижим, ручной ввод прерывает автопереход?",
    "18.1": "На холодном старте основной материал появляется без лишней задержки за второстепенными ресурсами?",
    "18.6": "Повторный вход использует кеш по назначению, обновление версии не оставляет устаревшие состояния или битые ссылки?",
    "18.5": "На разных экранах передаются подходящие ресурсы, нет неоправданных дублей и загрузки всего набора заранее?",
    "18.4": "При прокрутке и смене состояний нет воспроизводимых пропусков из-за тяжёлых задач или постоянных перерисовок?",
    "06.3": "Смысловой центр, подписи и значимые края сохраняются во всех используемых пропорциях?",
    "05.3": "Контуры, фокус, выбранное значение и графические маркеры различимы рядом с соседними поверхностями?",
}
OLD_GROUPS = (
    ("Визуал", 15),
    ("Поиск и выбор", 20),
    ("Объект", 20),
    ("Сохранённый выбор", 10),
    ("Целевое действие", 15),
    ("Доверие", 10),
    ("Удобство", 10),
)
OLD_FIELDS = ["id", "criterion", "score", "evidence"]
OLD_LABELS = (
    "Первый экран", "Фото и кадрирование", "Разнообразие",
    "Поиск", "Фильтры", "Навигация и возврат",
    "Галерея", "Ограничения", "Длительность или параметр",
    "Сохранение", "Сравнение", "Переход к оформлению",
    "Компактность", "Валидация", "Контекст",
    "Ответы на вопросы", "Доказательства", "Согласие",
    "Доступность на устройствах", "Язык и форматы", "Плавность",
)


def rubric(legacy):
    if legacy:
        items = {str(i + 1): (label, i // 3, "") for i, label in enumerate(OLD_LABELS)}
        return OLD_GROUPS, items

    groups, items = [], {}
    for line in RUBRIC.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            match = re.fullmatch(r"## (\d{2}) · (.+) · (\d+)%", line)
            if not match or int(match[1]) != len(groups) + 1 or int(match[3]) <= 0:
                raise ValueError(f"Bad group heading: {line}")
            groups.append((match[2], int(match[3])))
        if line.startswith("- **"):
            match = re.fullmatch(r"- \*\*(\d{2}\.\d) (.+?)\*\* — (.+)", line)
            group, slot = divmod(len(items), 6)
            if not match or match[1] != f"{group+1:02d}.{slot+1}" or len(groups) != group + 1:
                raise ValueError(f"Bad criterion: {line}")
            items[match[1]] = (match[2], group, match[3])
    if len(groups) != 20 or len(items) != 120 or sum(w for _, w in groups) != 100:
        raise ValueError("Invalid rubric size or weight")
    return groups, items


def template(path, legacy):
    _, items = rubric(legacy)
    fields = OLD_FIELDS if legacy else FIELDS
    with path.open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(fields)
        for key, (label, _, question) in items.items():
            row = [key, label, "", ""]
            writer.writerow(row if legacy else row + ["", "", question])


def parse_score(raw, key):
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation as error:
        raise ValueError(f"{key}: invalid score") from error
    if not value.is_finite() or value not in (Decimal(n) / 2 for n in range(21)):
        raise ValueError(f"{key}: expected 0 to 10 in steps of 0.5")
    return value


def read(path):
    results = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        if rows.fieldnames not in (FIELDS, OLD_FIELDS):
            raise ValueError("Unexpected columns. Use the template created with --init.")
        legacy = rows.fieldnames == OLD_FIELDS
        groups, items = rubric(legacy)
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f"Malformed CSV row at line {rows.line_num}")
            key = row["id"].strip()
            if key not in items or key in results:
                raise ValueError(f"Invalid or duplicate criterion {key}")
            label, group, question = items[key]
            if not row["evidence"].strip() or not row["criterion"].strip():
                raise ValueError(f"{key}: supply evidence or reason for omission")
            if not legacy and (row["criterion"].strip() != label or
                               row["check"].strip() not in (question, PRIOR_CHECKS.get(key))):
                raise ValueError(f"{key}: title or check differs from rubric")
            raw = row["score"].strip()
            status = row.get("status", "checked" if raw else "unknown").strip().lower()
            priority = row.get("priority", "").strip().upper()
            if status not in ("checked", "unknown", "na") or bool(raw) != (status == "checked"):
                raise ValueError(f"{key}: score required only for checked rows")
            value = parse_score(raw, key) if raw else None
            if priority not in ("", "P0", "P1", "P2", "P3"):
                raise ValueError(f"{key}: invalid priority")
            if priority and (status == "na" or value == 10):
                raise ValueError(f"{key}: priority incompatible with a 10 or na")
            if not legacy and value is not None and value < 10 and not priority:
                raise ValueError(f"{key}: missing priority")
            results[key] = (group, status, value, priority)
    if missing := sorted(items.keys() - results.keys()):
        raise ValueError("Missing rows: " + ", ".join(missing))
    if legacy and all(r[2] is None for r in results.values()):
        raise ValueError("No tested criteria")
    return groups, results, legacy


def fmt(number):
    return str(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def report(groups, results, legacy):
    # The common factor (six checks per group, three in v1) cancels in ratios.
    total = Decimal(0)
    applicable = checked = eligible_weight = tested_weight = 0
    print("Версия 1" if legacy else "Версия 2")
    for priority in ("P0", "P1", "P2", "P3"):
        ids = sorted(key for key, row in results.items() if row[3] == priority)
        if ids:
            print(f"{priority}: {', '.join(ids)}")
            if priority in ("P0", "P1"):
                print("Цель не подтверждена. Требуется устранить существенные дефекты.")
    for i, (name, w) in enumerate(groups):
        scope = [v for group, status, v, _ in results.values() if group == i and status != "na"]
        values = [v for v in scope if v is not None]
        applicable += len(scope)
        checked += len(values)
        total += sum(values) * w
        eligible_weight += len(scope) * w
        tested_weight += len(values) * w
        avg = fmt(sum(values) / len(values)) if values else "—"
        print(f"{name} ({w}%): {avg} · {len(values)}/{len(scope)}")
    if not legacy:
        print(f"Применимо: {applicable}/{len(results)} · {fmt(Decimal(eligible_weight)/6)}% веса карты")
        print(f"Не проверено: {applicable-checked} · Неприменимо: {len(results)-applicable}")
    if not tested_weight:
        print("Нет оценки · " + ("охват 0%" if applicable else "нет применимых критериев"))
        return
    status = "Итог" if checked == applicable else "Частично"
    coverage = Decimal(100) * tested_weight / eligible_weight
    print(f"{status}: {fmt(total/tested_weight)}/10 · {checked}/{applicable} · {fmt(coverage)}% веса")
    if not legacy and checked < applicable:
        high = total + 10 * (eligible_weight - tested_weight)
        print(f"Возможные границы: {fmt(total/eligible_weight)}–{fmt(high/eligible_weight)} из 10")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--init", action="store_true", help="create a blank review without overwriting")
    cli.add_argument("--legacy", action="store_true", help="create a v1 template with --init")
    args = cli.parse_args()
    if args.legacy and not args.init:
        cli.error("--legacy is only for --init. Existing files are detected automatically.")
    try:
        if args.init:
            template(args.file, args.legacy)
        else:
            report(*read(args.file))
    except (ValueError, OSError, csv.Error) as exc:
        cli.error(str(exc))
