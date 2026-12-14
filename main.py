"""Консольный интерфейс CLI."""

import argparse
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Утилита внешней сортировки больших текстовых и CSV-файлов.",
    )

    # Позиционный аргумент: один или несколько входных файлов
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
        help="Имя или индекс (с 0) столбца для сортировки CSV",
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

    args = parser.parse_args()
    return args


def main():
    args = parse_args()

    print(args.patterns)


if __name__ == "__main__":
    raise SystemExit(main())
