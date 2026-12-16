"""Внешняя сортировка TXT и CSV."""

import csv
import heapq
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from shutil import copyfileobj
from sys import getsizeof
from tempfile import TemporaryDirectory
from typing import Callable, Iterable

PathType = str | Path
Source = PathType | Iterable[PathType]
Key = Callable | str | int | None
DEFAULT_BLOCK = 10 * 1024 * 1024


def read_records(src: Path):
    """Последовательно возвращает записи из TXT или CSV."""
    with src.open("r", encoding="utf-8", newline="") as infile:
        if src.suffix.lower() == ".csv":
            yield from csv.reader(infile, delimiter=";")
        elif src.suffix.lower() == ".txt":
            for line in infile:
                yield line.rstrip("\r\n")
        else:
            raise ValueError("Неподдерживаемый формат файла")


def write_record(outfile, record, file_format: str) -> None:
    """Записывает одну запись в TXT или CSV."""
    if file_format == ".csv":
        csv.writer(outfile, delimiter=";", lineterminator="\r\n").writerow(record)
    elif file_format == ".txt":
        outfile.write(record + "\n")
    else:
        raise ValueError("Неподдерживаемый формат файла")


def _merge_files(paths, output, reverse, key):
    """Держит в куче не более одной текущей записи от каждой серии."""
    with ExitStack() as stack:
        inputs = [stack.enter_context(closing(read_records(p))) for p in paths]
        with output.open("w", encoding="utf-8", newline="") as outfile:
            for record in heapq.merge(*inputs, key=key, reverse=reverse):
                write_record(outfile, record, output.suffix.lower())


def merge_file(
    first: Path, second: Path, output: Path, reverse=False, key=None
) -> None:
    """Сливает два отсортированных файла без заголовков в третий."""
    paths = [Path(first), Path(second)]
    output = Path(output)
    if any(p.suffix.lower() != output.suffix.lower() for p in paths):
        raise ValueError("Форматы файлов должны совпадать")
    if output.exists() and any(output.samefile(p) for p in paths):
        raise ValueError("Выходной файл не должен совпадать с входными")
    _merge_files(paths, output, reverse, key)


def _blocks(records, limit):
    """Оценивает память списка, записей и строк внутри CSV-записей."""
    block = []
    used = 0
    for record in records:
        size = getsizeof(record)
        if isinstance(record, list):
            size += sum(map(getsizeof, record))
        block.append(record)
        if len(block) > 1 and used + size + getsizeof(block) > limit:
            block.pop()
            yield block
            block = [record]
            used = 0
        used += size
    if block:
        yield block


def _write_block(block, path, reverse, key):
    """Сортирует один блок в памяти и выгружает его на диск."""
    block.sort(key=key, reverse=reverse)
    with path.open("w", encoding="utf-8", newline="") as outfile:
        for record in block:
            write_record(outfile, record, path.suffix)
    return path


@dataclass
class _Runs:
    """Параметры и имена временных серий одной сортировки."""

    directory: Path
    suffix: str
    reverse: bool
    key: Callable | None
    nflows: int
    limit: int | None

    def __post_init__(self):
        """Проверяет ограничения и создаёт каталог для серий."""
        if self.nflows < 1 or (self.limit is not None and self.limit < 1):
            raise ValueError(
                "Количество потоков и размер блока должны быть положительными"
            )
        self.directory.mkdir(parents=True, exist_ok=True)
        self.indices = count()

    def path(self):
        """Выдаёт следующее имя серии."""
        while True:
            path = self.directory / f"run_{next(self.indices)}{self.suffix}"
            if not path.exists():
                return path

    def sorted_blocks(self, records):
        """Ограничивает число отправленных в пул блоков числом потоков."""
        paths = []
        pending = deque()
        with ThreadPoolExecutor(self.nflows) as pool:
            for block in _blocks(records, self.limit or DEFAULT_BLOCK):
                pending.append(
                    pool.submit(
                        _write_block, block, self.path(), self.reverse, self.key
                    )
                )
                if len(pending) == self.nflows:
                    paths.append(pending.popleft().result())
            paths.extend(task.result() for task in pending)
        return paths

    def natural(self, records):
        """Начинает новую серию при нарушении порядка, сразу записывая строки."""
        paths = []
        previous = None
        outfile = None
        with ExitStack() as stack:
            for record in records:
                value = self.key(record) if self.key is not None else record
                if outfile is None or (
                    previous < value if self.reverse else value < previous
                ):
                    stack.close()
                    paths.append(self.path())
                    outfile = stack.enter_context(
                        paths[-1].open("w", encoding="utf-8", newline="")
                    )
                write_record(outfile, record, self.suffix)
                previous = value
        return paths

    def merge(self, paths):
        """Удаляет использованные серии после успешного слияния."""
        if len(paths) == 1:
            return paths[0]
        output = self.path()
        _merge_files(paths, output, self.reverse, self.key)
        for path in paths:
            path.unlink()
        return output

    def balanced(self, paths, ways):
        """За проход объединяет соседние группы из не более чем ways серий."""
        with ThreadPoolExecutor(self.nflows) as pool:
            while len(paths) > 1:
                groups = (paths[i : i + ways] for i in range(0, len(paths), ways))
                paths = list(pool.map(self.merge, groups))
        return paths[0]

    def planned(self, paths, plan):
        """Назначает серии листьям слева направо для устойчивости при равных ключах."""
        source = iter(paths)

        def execute(node):
            """Пустые места в распределении заменяет фиктивными сериями."""
            if node is None:
                return next(source, None)
            group = [execute(child) for child in node]
            real = [path for path in group if path is not None]
            return self.merge(real) if real else None

        return execute(plan)

    def finish(self, parts, algorithm, nways):
        """Выбирает схему слияния готовых серий."""
        if not parts:
            return None
        if algorithm == "polyphase":
            return self.planned(parts, _polyphase_plan(len(parts)))
        if algorithm == "cascade":
            return self.planned(parts, _cascade_plan(len(parts)))
        return self.balanced(parts, nways)


def split_sorted_runs(
    src: Path, temp_dir: Path, reverse=False, key=None, bsize=None, nflows=1
) -> list[Path]:
    """Разбивает файл без заголовка на отсортированные блоки размером до bsize байт."""
    src = Path(src)
    runs = _Runs(Path(temp_dir), src.suffix.lower(), reverse, key, nflows, bsize)
    with closing(read_records(src)) as records:
        return runs.sorted_blocks(records)


def split_natural_runs(
    src: Path, temp_dir: Path, reverse=False, key=None
) -> list[Path]:
    """Разбивает файл без заголовка на максимальные упорядоченные серии."""
    src = Path(src)
    runs = _Runs(Path(temp_dir), src.suffix.lower(), reverse, key, 1, None)
    with closing(read_records(src)) as records:
        return runs.natural(records)


def _polyphase_plan(total):
    """Строит дерево слияний для трёх лент с распределением Фибоначчи."""
    large, small = 1, 0
    while large + small < total:
        large, small = large + small, large
    first, second = deque([None] * large), deque([None] * small)
    while second:
        output = deque()
        while second:
            output.append((first.popleft(), second.popleft()))
        first, second = output, first
    return first[0]


def _cascade_plan(total):
    """Планирует каскады на четырёх лентах, уменьшая число входов от 3 до 1."""
    sizes = (1, 0, 0)
    while sum(sizes) < total:
        sizes = (sum(sizes), sizes[0] + sizes[1], sizes[0])
    tapes = [deque([None] * size) for size in sizes]
    while tapes[1]:
        outputs = []
        while tapes:
            output = deque()
            while tapes[-1]:
                output.append(tuple(tape.popleft() for tape in tapes))
            outputs.append(output)
            tapes.pop()
        tapes = outputs
    return tapes[0][0]


def _paths(src, output):
    """Проверяет форматы и выбирает место сохранения результата."""
    paths = [Path(src)] if isinstance(src, (str, Path)) else list(map(Path, src))
    if not paths:
        raise ValueError("Не указаны входные файлы")
    if output is None and len(paths) > 1:
        raise ValueError("Для нескольких файлов укажите выходной файл")
    target = paths[0] if output is None else Path(output)
    suffix = target.suffix.lower()
    if suffix not in (".txt", ".csv") or any(p.suffix.lower() != suffix for p in paths):
        raise ValueError("Все файлы должны быть одного формата TXT или CSV")
    if (
        output is not None
        and target.exists()
        and any(target.samefile(p) for p in paths)
    ):
        raise ValueError("Для сортировки на месте не указывайте output")
    return paths, target


def _column_key(paths, key):
    """Возвращает функцию сравнения по столбцу и необязательный заголовок."""
    if paths[0].suffix.lower() == ".txt":
        if key is not None and not callable(key):
            raise ValueError("Для TXT ключ должен быть функцией")
        return key, None
    if callable(key):
        return key, None
    header = None
    if isinstance(key, str):
        for path in paths:
            with closing(read_records(path)) as records:
                header = next(records, None)
            if header is not None:
                break
        if header is None:
            return None, None
        if key not in header:
            raise ValueError(f"Нет столбца {key!r} в заголовке CSV")
        key = header.index(key)
    if not isinstance(key, int) or key < 0:
        raise ValueError("Для CSV укажите имя столбца, индекс с нуля или функцию")

    def column(row):
        """Проверяет наличие требуемого поля в каждой записи."""
        if key >= len(row):
            raise ValueError(f"В записи CSV отсутствует столбец с индексом {key}")
        return row[key]

    return column, header


def _records(paths, header):
    """Последовательно читает файлы, пропуская совпадающие заголовки."""
    for path in paths:
        with closing(read_records(path)) as records:
            if header is not None and next(records, header) != header:
                raise ValueError(f"Заголовок CSV не совпадает в файле {path}")
            yield from records


def _save(result, target, directory, header):
    """Подменяет файл только после успешной записи всего результата."""
    if result is None or header is not None:
        staged = directory / "result"
        with staged.open("w", encoding="utf-8", newline="") as outfile:
            if header is not None:
                write_record(outfile, header, ".csv")
            if result is not None:
                with result.open("r", encoding="utf-8", newline="") as infile:
                    copyfileobj(infile, outfile)
        result = staged
    result.replace(target)


def _sort(src, output, reverse, key, nflows, bsize, algorithm, nways=2):
    """Выполняет разбиение, слияние и сохранение на одном диске."""
    if nways < 2:
        raise ValueError("Количество путей должно быть не меньше двух")
    paths, target = _paths(src, output)
    key, header = _column_key(paths, key)
    with TemporaryDirectory(dir=target.parent) as temp:
        runs = _Runs(Path(temp), target.suffix.lower(), reverse, key, nflows, bsize)
        with closing(_records(paths, header)) as records:
            if algorithm == "natural":
                parts = runs.natural(records)
            else:
                parts = runs.sorted_blocks(records)
        _save(runs.finish(parts, algorithm, nways), target, runs.directory, header)


def natural_merge_sort(
    src: Source,
    output: PathType | None = None,
    reverse: bool = False,
    key: Key = None,
    nflows: int = 1,
    bsize: int | None = None,
) -> None:
    """Естественное слияние."""
    _sort(src, output, reverse, key, nflows, bsize, "natural")


def balanced_merge_sort(
    src: Source,
    output: PathType | None = None,
    reverse: bool = False,
    key: Key = None,
    nflows: int = 1,
    bsize: int | None = None,
) -> None:
    """Двухпутевое сбалансированное слияние отсортированных блоков."""
    _sort(src, output, reverse, key, nflows, bsize, "balanced")


def multiway_merge_sort(
    src: Source,
    output: PathType | None = None,
    reverse: bool = False,
    key: Key = None,
    nflows: int = 1,
    bsize: int | None = None,
    nways: int = 4,
) -> None:
    """Метод N-путевое."""
    _sort(src, output, reverse, key, nflows, bsize, "multiway", nways)


def polyphase_merge_sort(
    src: Source,
    output: PathType | None = None,
    reverse: bool = False,
    key: Key = None,
    nflows: int = 1,
    bsize: int | None = None,
) -> None:
    """Многофазная сортировка."""
    _sort(src, output, reverse, key, nflows, bsize, "polyphase")


def cascade_merge_sort(
    src: Source,
    output: PathType | None = None,
    reverse: bool = False,
    key: Key = None,
    nflows: int = 1,
    bsize: int | None = None,
) -> None:
    """Каскадное слияние."""
    _sort(src, output, reverse, key, nflows, bsize, "cascade")


my_sort = multiway_merge_sort
