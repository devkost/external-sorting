"""Консольный интерфейс CLI."""

import argparse
import csv
from pathlib import Path

import external_sort

ALGORITHMS = {
    "natural": external_sort.natural_merge_sort,  # Естественное слияние
    "balanced": external_sort.balanced_merge_sort,  # Двухпутевое сбалансированное слияние
    "multiway": external_sort.multiway_merge_sort,  # N-путевое слияние
    "polyphase": external_sort.polyphase_merge_sort,  # Многофазная сортировка (Фибоначчиевая)
    "cascade": external_sort.cascade_merge_sort,  # Каскадное слияние
}


def parse_args():
    """Разбирает параметры запуска утилиты."""
    parser = argparse.ArgumentParser(
        description="Утилита внешней сортировки больших текстовых и CSV-файлов.",
    )

    parser.add_argument(
        "-a",
        "--algorithm",
        choices=ALGORITHMS,
        default="multiway",
        help="Алгоритм сортировки (по умолчанию multiway)",
    )
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        nargs="+",
        required=True,
        help="Путь к одному или нескольким входным файлам",
    )

    # Обязательный выходной файл
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        type=Path,
        help="Путь к итоговому отсортированному файлу",
    )

    # Направление сортировки
    parser.add_argument(
        "-r",
        "--reverse",
        action="store_true",
        help="Сортировать по невозрастанию (по умолчанию — по неубыванию)",
    )

    # Ключ для CSV
    parser.add_argument(
        "-k",
        "--key",
        type=str,
        default=None,
        help="Для CSV с разделителем «;» укажите имя столбца с заголовком "
        "или индекс с нуля без заголовка",
    )

    # Количество потоков
    parser.add_argument(
        "-t",
        "--threads",
        type=int,
        default=4,
        help="Количество потоков для сортировки блоков (по умолчанию: 4)",
    )

    # Ограничение памяти на блок (мег.)
    parser.add_argument(
        "-m",
        "--memory-limit",
        type=int,
        default=10,
        help="Максимальный размер одного блока в памяти в МБ (по умолчанию: 10)",
    )

    # Кол-во одновременно сливаемых серий
    parser.add_argument(
        "-n",
        "--nways",
        type=int,
        default=4,
        help="Количество путей N-путевого слияния (по умолчанию: 4)",
    )

    return parser.parse_args()


def main():
    """Запускает выбранную сортировку и сообщает об ошибках ввода."""
    args = parse_args()
    key = args.key
    if key is not None and key.isdecimal():
        key = int(key)
    options = {"nways": args.nways} if args.algorithm == "multiway" else {}
    try:
        ALGORITHMS[args.algorithm](
            args.file,
            args.output,
            reverse=args.reverse,
            key=key,
            nflows=args.threads,
            bsize=args.memory_limit * 1024 * 1024,
            **options,
        )
    except (ValueError, OSError, csv.Error) as error:
        raise SystemExit(f"Ошибка сортировки: {error}") from error


if __name__ == "__main__":
    raise SystemExit(main())
