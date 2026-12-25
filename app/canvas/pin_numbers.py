"""Numeracja rzędów płytek na schemacie."""


def board_numbers(definition, rect):
    pins = definition.pins
    if definition.name not in {"Arduino Mega 2560", "STM32 Nucleo-F401RE"}:
        return {p.number: i+1 for i, p in enumerate(pins)}
    top = sorted((p for p in pins if p.y == rect.top()), key=lambda p: -p.x)
    left = sorted((p for p in pins if p.x == rect.left()), key=lambda p: p.y)
    bottom = sorted((p for p in pins if p.y == rect.bottom()), key=lambda p: p.x)
    right = sorted((p for p in pins if p.x == rect.right()), key=lambda p: p.y)
    if definition.name == "STM32 Nucleo-F401RE":
        order = left + bottom + right + top
    else:
        order = top + left + bottom + right
    return {p.number: i+1 for i, p in enumerate(order)}
