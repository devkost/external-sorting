import os
from pathlib import Path
from typing import Callable, Optional  # noqa: UP035


def merge_file(
    first: Path,
    second: Path,
    output: Path,
    reverse: bool = False,
    key: Optional[Callable] = None,  # noqa: UP045
) -> None:
    """Сливает два отсортированных текстовых файла."""
    with (
        open(first, "r", encoding="utf-8") as file1,
        open(second, "r", encoding="utf-8") as file2,
        open(output, "w", encoding="utf-8") as outfile,
    ):
        line1 = file1.readline()
        line2 = file2.readline()

        while line1 and line2:
            if key is not None:
                value1 = key(line1.rstrip("\n"))
                value2 = key(line2.rstrip("\n"))
            else:
                value1 = line1.rstrip("\n")
                value2 = line2.rstrip("\n")

            if (not reverse and value1 <= value2) or (reverse and value1 >= value2):
                outfile.write(line1.rstrip("\n") + "\n")
                line1 = file1.readline()
            else:
                outfile.write(line2.rstrip("\n") + "\n")
                line2 = file2.readline()

        while line1:
            outfile.write(line1.rstrip("\n") + "\n")
            line1 = file1.readline()

        while line2:
            outfile.write(line2.rstrip("\n") + "\n")
            line2 = file2.readline()


def split_natural_runs(
    src: Path,
    temp_dir: Path,
    reverse: bool = False,
    key: Optional[Callable] = None,  # noqa: UP045
) -> list[Path]:
    """Разбивает исходный файл на естественные серии."""
    paths = []
    run_index = 0

    with open(src, "r", encoding="utf-8") as infile:
        previous = infile.readline()

        if previous == "":
            return paths

        if not os.path.exists(temp_dir):
            os.makedirs(temp_dir, exist_ok=True)

        path = temp_dir / f"run_{run_index}.txt"
        paths.append(path)

        outfile = open(path, "w", encoding="utf-8")  # noqa: SIM115

        try:
            outfile.write(previous.rstrip("\n") + "\n")

            for current in infile:
                if key is not None:
                    previous_value = key(previous.rstrip("\n"))
                    current_value = key(current.rstrip("\n"))
                else:
                    previous_value = previous.rstrip("\n")
                    current_value = current.rstrip("\n")

                if (not reverse and current_value < previous_value) or (
                    reverse and current_value > previous_value
                ):
                    outfile.close()

                    run_index += 1
                    path = temp_dir / f"run_{run_index}.txt"
                    paths.append(path)

                    outfile = open(path, "w", encoding="utf-8")  # noqa: SIM115

                outfile.write(current.rstrip("\n") + "\n")
                previous = current

        finally:
            outfile.close()

    return paths


split_natural_runs(Path("test.txt"), Path("test_dir"))
