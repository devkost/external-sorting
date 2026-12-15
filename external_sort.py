import csv
from contextlib import closing
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable, Optional  # noqa: UP035


def read_records(src: Path):
    """Последовательно возвращает записи из TXT или CSV."""
    with open(src, "r", encoding="utf-8", newline="") as infile:
        if src.suffix.lower() == ".csv":
            reader = csv.reader(infile, delimiter=";")
            yield from reader

        elif src.suffix.lower() == ".txt":
            for line in infile:
                yield line.rstrip("\r\n")

        else:
            raise ValueError("Неподдерживаемый формат файла")


def write_record(outfile, record, file_format: str) -> None:
    """Записывает одну запись в TXT или CSV."""
    if file_format == ".csv":
        writer = csv.writer(
            outfile,
            delimiter=";",
            lineterminator="\n",
        )
        writer.writerow(record)

    elif file_format == ".txt":
        outfile.write(record + "\n")

    else:
        raise ValueError("Неподдерживаемый формат файла")


def merge_file(
    first: Path,
    second: Path,
    output: Path,
    reverse: bool = False,
    key: Optional[Callable] = None,  # noqa: UP045
) -> None:
    """Сливает два отсортированных текстовых файла."""
    file_format = first.suffix.lower()

    if file_format != second.suffix.lower():
        raise ValueError("Форматы входных файлов должны совпадать")

    if file_format != output.suffix.lower():
        raise ValueError("Формат выходного файла должен совпадать")

    if output.resolve() in (first.resolve(), second.resolve()):
        raise ValueError("Выходной файл не должен совпадать с входными")

    with (
        closing(read_records(first)) as file1,
        closing(read_records(second)) as file2,
        open(output, "w", encoding="utf-8", newline="") as outfile,
    ):
        line1 = next(file1, None)
        line2 = next(file2, None)

        while line1 is not None and line2 is not None:
            if key is not None:
                value1 = key(line1)
                value2 = key(line2)
            else:
                value1 = line1
                value2 = line2

            if (not reverse and value1 <= value2) or (reverse and value1 >= value2):
                write_record(outfile, line1, file_format)
                line1 = next(file1, None)
            else:
                write_record(outfile, line2, file_format)
                line2 = next(file2, None)

        while line1 is not None:
            write_record(outfile, line1, file_format)
            line1 = next(file1, None)

        while line2 is not None:
            write_record(outfile, line2, file_format)
            line2 = next(file2, None)


def split_natural_runs(
    src: Path,
    temp_dir: Path,
    reverse: bool = False,
    key: Optional[Callable] = None,  # noqa: UP045
) -> list[Path]:
    """Разбивает исходный файл на естественные серии."""
    paths = []
    run_index = 0
    file_format = src.suffix.lower()

    with closing(read_records(src)) as infile:
        previous = next(infile, None)

        if previous is None:
            return paths

        temp_dir.mkdir(parents=True, exist_ok=True)

        path = temp_dir / f"run_{run_index}{file_format}"
        paths.append(path)

        outfile = open(path, "w", encoding="utf-8", newline="")  # noqa: SIM115

        try:
            write_record(outfile, previous, file_format)

            for current in infile:
                if key is not None:
                    previous_value = key(previous)
                    current_value = key(current)
                else:
                    previous_value = previous
                    current_value = current

                if (not reverse and current_value < previous_value) or (
                    reverse and current_value > previous_value
                ):
                    outfile.close()

                    run_index += 1
                    path = temp_dir / f"run_{run_index}{file_format}"
                    paths.append(path)

                    outfile = open(path, "w", encoding="utf-8", newline="")  # noqa: SIM115

                write_record(outfile, current, file_format)
                previous = current

        finally:
            outfile.close()

    return paths


def natural_merge_sort(
    src: Path,
    output: Optional[Path] = None,
    reverse: bool = False,
    key: Optional[Callable] = None,
):
    """Метод естественного слияния."""
    file_format = src.suffix.lower()
    run_index = 0

    with TemporaryDirectory() as temp_dir:
        directory = Path(temp_dir)

        run_paths = split_natural_runs(src, directory, reverse, key)

        if len(run_paths) <= 0:
            return []

        while len(run_paths) > 1:
            new_paths = []

            for i in range(0, len(run_paths), 2):
                first = run_paths[i]
                if i + 1 < len(run_paths):
                    second = run_paths[i + 1]

                    path = directory / f"merge_{run_index}{file_format}"

                    merge_file(
                        first=first,
                        second=second,
                        output=path,
                        reverse=reverse,
                        key=key,
                    )

                    new_paths.append(path)
                    run_index += 1
                else:
                    new_paths.append(first)

            run_paths = new_paths


# a = split_natural_runs(Path("test.csv"), Path("test_dir"), key=itemgetter(0))
