# SPDX-License-Identifier: Apache-2.0
"""A small assembler for the PlayStation's R3000A.

The source is what a MIPS assembler reads with `.set noreorder`: the
instruction behind a branch runs before the branch is taken, and a loaded
register is not there yet for the very next instruction. The board does not
mind the second rule, but the chip does, so a program that breaks it is refused.
"""
import re
from struct import pack

REGISTERS = ("zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 "
             "s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra").split()
THREE = dict(addu=0x21, subu=0x23, **{"and": 0x24, "or": 0x25}, xor=0x26, nor=0x27, slt=0x2A, sltu=0x2B)
SHIFTS = dict(sll=0x00, srl=0x02, sra=0x03)
BY_REGISTER = dict(sllv=0x04, srlv=0x06, srav=0x07)
IMMEDIATE = dict(addiu=0x09, slti=0x0A, sltiu=0x0B, andi=0x0C, ori=0x0D, xori=0x0E)
LOADS = dict(lb=0x20, lh=0x21, lw=0x23, lbu=0x24, lhu=0x25)
STORES = dict(sb=0x28, sh=0x29, sw=0x2B)
BRANCHES = dict(beq=0x04, bne=0x05, blez=0x06, bgtz=0x07, bltz=0x01, bgez=0x01)


class Program:
    def __init__(self, source, origin, symbols):
        """Names in `symbols` are numbers, or registers if they stand for one of their names."""
        self.symbols, self.registers = {}, {name: i for i, name in enumerate(REGISTERS)}
        for name, value in symbols.items():
            if isinstance(value, str):
                self.registers[name] = REGISTERS.index(value)
            else:
                self.symbols[name] = value
        self.origin, self.lines = origin, []
        labels = {}
        for number, line in enumerate(source.splitlines(), 1):
            line = line.split(";")[0].strip()
            while match := re.match(r"(\w+):\s*", line):
                if match[1] in labels:
                    raise ValueError(f"line {number}: {match[1]} is there twice")
                labels[match[1]] = origin+4*len(self.lines)
                line = line[match.end():]
            if line:
                op, _, rest = line.partition(" ")
                self.expand(number, op, [part.strip() for part in rest.split(",")] if rest.strip() else [])
        self.labels = labels
        self.symbols.update(labels)
        self.words, self.reads, self.loads, self.jumps = [], [], [], []
        for at, (number, op, args) in enumerate(self.lines):
            try:
                self.encode(at, op, args)
            except (KeyError, IndexError, NameError, SyntaxError, TypeError) as exc:
                raise ValueError(f"line {number}: {op} {', '.join(args)}: {exc!r}") from None
            except ValueError as exc:
                raise ValueError(f"line {number}: {exc}") from None
        self.check()

    def value(self, text):
        return eval(text, {"__builtins__": {}}, self.symbols)

    def expand(self, number, op, args):
        """Names for one or two instructions."""
        put = lambda *line: self.lines.append((number, line[0], list(line[1:])))
        if op == "nop":
            put("sll", "zero", "zero", "0")
        elif op == "move":
            put("addu", args[0], args[1], "zero")
        elif op == "b":
            put("beq", "zero", "zero", args[0])
        elif op in ("beqz", "bnez"):
            put(op[:-1], args[0], "zero", args[1])
        elif op == "li":
            value = self.value(args[1]) & 0xFFFFFFFF
            if value < 0x8000 or value >= 0xFFFF8000:
                put("addiu", args[0], "zero", str(value if value < 0x8000 else value-(1 << 32)))
            elif value < 0x10000:
                put("ori", args[0], "zero", str(value))
            else:
                put("lui", args[0], str(value >> 16))
                if value & 0xFFFF:
                    put("ori", args[0], args[0], str(value & 0xFFFF))
        else:
            put(op, *args)

    def encode(self, at, op, args):
        reg, value, pc = self.registers.__getitem__, self.value, self.origin+4*at
        reads, load, jump = (), None, None

        def number(text, low, high):
            n = value(text)
            if not low <= n <= high:
                raise ValueError(f"{text} is {n}, outside of {low} to {high}")
            return n

        def place(text):
            offset, base = re.fullmatch(r"(.*)\((\w+)\)", text).groups()
            return number(offset or "0", -32768, 32767) & 0xFFFF, reg(base)
        if op in THREE:
            d, s, t = map(reg, args)
            word, reads = s << 21 | t << 16 | d << 11 | THREE[op], (s, t)
        elif op in SHIFTS:
            d, t = reg(args[0]), reg(args[1])
            word, reads = t << 16 | d << 11 | number(args[2], 0, 31) << 6 | SHIFTS[op], (t,)
        elif op in BY_REGISTER:
            d, t, s = map(reg, args)
            word, reads = s << 21 | t << 16 | d << 11 | BY_REGISTER[op], (s, t)
        elif op in IMMEDIATE:
            t, s = reg(args[0]), reg(args[1])
            signed = op in ("addiu", "slti", "sltiu")
            n = number(args[2], -32768 if signed else 0, 32767 if signed else 65535)
            word, reads = IMMEDIATE[op] << 26 | s << 21 | t << 16 | n & 0xFFFF, (s,)
        elif op == "lui":
            word = 0x0F << 26 | reg(args[0]) << 16 | number(args[1], 0, 65535)
        elif op in LOADS:
            offset, base = place(args[1])
            load = reg(args[0])
            word, reads = LOADS[op] << 26 | base << 21 | load << 16 | offset, (base,)
        elif op in STORES:
            offset, base = place(args[1])
            word, reads = STORES[op] << 26 | base << 21 | reg(args[0]) << 16 | offset, (base, reg(args[0]))
        elif op in BRANCHES:
            *regs, target = args
            regs = tuple(map(reg, regs))
            if len(regs) != (2 if op in ("beq", "bne") else 1):
                raise ValueError(f"{op} compares other registers")
            away = value(target)-pc-4 >> 2
            if not -32768 <= away < 32768:
                raise ValueError(f"{target} is too far away")
            word = BRANCHES[op] << 26 | regs[0] << 21 | (regs[1] if len(regs) > 1 else op == "bgez") << 16 | away & 0xFFFF
            reads, jump = regs, (value(target), not (op == "beq" and regs[0] == regs[1]))
        elif op in ("j", "jal"):
            target = value(args[0])
            word, jump = (2 if op == "j" else 3) << 26 | target >> 2 & 0x3FFFFFF, (target, False)
        elif op == "jr":
            word, reads, jump = reg(args[0]) << 21 | 8, (reg(args[0]),), (None, False)
        elif op == "syscall":
            word = 12  # The board's processor sleeps for one interval.
        else:
            raise ValueError(f"there is no {op}")
        self.words.append(word)
        self.reads.append(reads)
        self.loads.append(load)
        self.jumps.append(jump)

    def check(self):
        def fail(at, text):
            raise ValueError(f"line {self.lines[at][0]}: {text}")
        for at, jump in enumerate(self.jumps):
            if jump and (at+1 == len(self.words) or self.jumps[at+1]):
                fail(at, "a branch needs another instruction behind it")
            if jump and self.lines[at+1][0] == (self.lines[at+2][0] if at+2 < len(self.lines) else 0):
                fail(at+1, "only one instruction fits behind a branch")
        for at, load in enumerate(self.loads):
            if not load:
                continue
            behind = [at+1]
            if at and (jump := self.jumps[at-1]):  # It runs before the first instruction there.
                target, falls = jump
                behind = [at+1]*falls+([] if target is None else [(target-self.origin) >> 2])
            for i in behind:
                if 0 <= i < len(self.reads) and load in self.reads[i]:
                    fail(i, f"{REGISTERS[load]} is still being loaded")

    def bytes(self):
        return pack(f"<{len(self.words)}I", *self.words)
