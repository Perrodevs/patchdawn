"""Fixed coding tasks for /eval. Every file is fictional and written for this check.

The hidden check never reaches the model on its first attempt. Changing any task
changes the suite identifier, so older results are not compared with newer ones.
"""

import hashlib
import json
from dataclasses import astuple, dataclass

CHECK = "test_eval.py"


@dataclass(frozen=True)
class Task:
    name: str
    kind: str
    prompt: str
    files: dict
    # Assertions run inside one unittest method.
    check: str
    # A known answer as (file, before, after). It proves that the task is solvable.
    answer: tuple

    def test(self):
        body = "\n".join("        " + line for line in self.check.strip().splitlines())
        return (
            "import unittest\n\n\nclass Check(unittest.TestCase):\n"
            f"    def test_task(self):\n{body}\n"
        )

    def overlay(self):
        return {CHECK: self.test()}


def _task(name, kind, prompt, source, check, *answer, file="app.py", extra=None):
    files = {file: source.strip() + "\n", **(extra or {})}
    edits = tuple(edit if len(edit) == 3 else (file, *edit) for edit in answer)
    return Task(name, kind, prompt, files, check, edits)


CART = """
def subtotal(items):
    return sum(price * count for price, count in items)


def shipping(total):
    if total >= 50:
        return 0
    return 6


def total(items):
    value = subtotal(items)
    return value + shipping(value)
"""

_CITIES = ("Bogota", "Cusco", "Lima", "Quito", "Santiago", "Sucre", "Tunja", "Valdivia")
# Nearly identical blocks. An edit must name enough context to reach only one.
ROUTES = "\n\n\n".join(
    f"def {city.lower()}(weight):\n    base = 10\n    extra = 2\n"
    f"    if weight > 20:\n        extra = 5\n    return base + weight * extra"
    for city in _CITIES
)
LEDGER = """
class Ledger:
    def __init__(self):
        self.accounts = {}
        self.log = []

    def open(self, name, amount=0):
        if name in self.accounts:
            raise ValueError("Account exists")
        self.accounts[name] = amount
        self.log.append(("open", name, amount))

    def deposit(self, name, amount):
        self.accounts[name] += amount
        self.log.append(("deposit", name, amount))

    def withdraw(self, name, amount):
        if self.accounts[name] < amount:
            raise ValueError("Not enough money")
        self.accounts[name] -= amount
        self.log.append(("withdraw", name, amount))

    def transfer(self, source, target, amount):
        self.withdraw(source, amount)
        self.deposit(target, amount)
"""

TASKS = (
    # Fix one clear defect.
    _task(
        "off-by-one",
        "fix",
        "pages() returns one page too many when the items fill the last page exactly. Fix it in app.py.",
        "def pages(items, size):\n    return items // size + 1",
        "from app import pages\nself.assertEqual([pages(n, 10) for n in (0, 1, 10, 11, 20)], [0, 1, 1, 2, 2])",
        ("    return items // size + 1", "    return (items + size - 1) // size"),
    ),
    _task(
        "mutable-default",
        "fix",
        "Calling add_tag('a') and then add_tag('b') returns ['a', 'b'] the second time. Each call without a list must start empty. Fix app.py.",
        "def add_tag(tag, tags=[]):\n    tags.append(tag)\n    return tags",
        "from app import add_tag\nadd_tag('a')\nself.assertEqual(add_tag('b'), ['b'])\nown = ['x']\nself.assertEqual(add_tag('y', own), ['x', 'y'])",
        (
            "def add_tag(tag, tags=[]):\n",
            "def add_tag(tag, tags=None):\n    if tags is None:\n        tags = []\n",
        ),
    ),
    _task(
        "leap-year",
        "fix",
        "is_leap() says 1900 is a leap year. Years divisible by 100 are leap years only when they are also divisible by 400. Fix app.py.",
        "def is_leap(year):\n    return year % 4 == 0",
        "from app import is_leap\nself.assertEqual([is_leap(y) for y in (1900, 2000, 2023, 2024)], [False, True, False, True])",
        (
            "return year % 4 == 0",
            "return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)",
        ),
    ),
    # Add behavior to an existing file.
    _task(
        "slugify",
        "add",
        "Add slugify(text) to app.py. It returns the words in lower case joined by single hyphens, without punctuation. For example 'Hello,  World!' becomes 'hello-world'.",
        "import re\n\n\ndef words(text):\n    return re.findall(r'[a-zA-Z0-9]+', text)",
        "from app import slugify\nself.assertEqual(slugify('Hello,  World!'), 'hello-world')\nself.assertEqual(slugify('  A b 3 '), 'a-b-3')\nself.assertEqual(slugify('!!'), '')",
        (
            "    return re.findall(r'[a-zA-Z0-9]+', text)",
            "    return re.findall(r'[a-zA-Z0-9]+', text)\n\n\ndef slugify(text):\n    return '-'.join(words(text)).lower()",
        ),
    ),
    _task(
        "discount",
        "add",
        "Add an optional discount parameter to total() in app.py. It is a percentage from 0 to 100 applied to the subtotal before shipping is calculated. The default is 0.",
        CART,
        "from app import total\nself.assertEqual(total([(10, 2)]), 26)\nself.assertEqual(total([(100, 1)], discount=20), 80)\nself.assertEqual(total([(60, 1)], discount=50), 36)",
        (
            "def total(items):\n    value = subtotal(items)",
            "def total(items, discount=0):\n    value = subtotal(items) * (100 - discount) / 100",
        ),
    ),
    _task(
        "duration",
        "add",
        "Add format_time(seconds) to app.py. It returns H:MM:SS, for example 3661 becomes '1:01:01' and 59 becomes '0:00:59'.",
        "SECONDS = 60\n\n\ndef minutes(value):\n    return value * SECONDS",
        "from app import format_time\nself.assertEqual([format_time(n) for n in (0, 59, 3661, 36000)], ['0:00:00', '0:00:59', '1:01:01', '10:00:00'])",
        (
            "    return value * SECONDS",
            "    return value * SECONDS\n\n\ndef format_time(seconds):\n    return f'{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}'",
        ),
    ),
    # Create a new file.
    _task(
        "new-module",
        "create",
        "Create colors.py with a function to_hex(red, green, blue) that returns a string like '#ff0080' in lower case.",
        "NAME = 'palette'",
        "from colors import to_hex\nself.assertEqual(to_hex(255, 0, 128), '#ff0080')\nself.assertEqual(to_hex(0, 0, 0), '#000000')",
        (
            "colors.py",
            "",
            "def to_hex(red, green, blue):\n    return f'#{red:02x}{green:02x}{blue:02x}'\n",
        ),
    ),
    _task(
        "new-class",
        "create",
        "Create counter.py with a class Counter. add(name) counts one more of that name and top() returns the most counted name, or None when empty.",
        "NAME = 'votes'",
        "from counter import Counter\nc = Counter()\nself.assertIsNone(c.top())\nfor name in ('a', 'b', 'b'):\n    c.add(name)\nself.assertEqual(c.top(), 'b')",
        (
            "counter.py",
            "",
            "class Counter:\n    def __init__(self):\n        self.counts = {}\n\n    def add(self, name):\n        self.counts[name] = self.counts.get(name, 0) + 1\n\n    def top(self):\n        return max(self.counts, key=self.counts.get, default=None)\n",
        ),
    ),
    # Change several places together.
    _task(
        "rename",
        "multi",
        "Rename the function calc to net_price everywhere in the project.",
        "from prices import calc\n\n\ndef label(price):\n    return f'${calc(price)}'",
        "import app, prices\nself.assertEqual(app.label(100), '$90')\nself.assertEqual(prices.net_price(10), 9)\nself.assertFalse(hasattr(prices, 'calc'))",
        ("prices.py", "def calc(", "def net_price("),
        ("from prices import calc", "from prices import net_price"),
        ("{calc(price)}", "{net_price(price)}"),
        extra={"prices.py": "def calc(price):\n    return price * 9 // 10\n"},
    ),
    _task(
        "two-files",
        "multi",
        "Add a currency setting equal to 'EUR' in config.py and use it in receipt() in app.py, so receipt(5) returns '5 EUR'.",
        "import config\n\n\ndef receipt(amount):\n    return f'{amount}'",
        "import importlib, app, config\nself.assertEqual(app.receipt(5), '5 EUR')\nvalues = [k for k, v in vars(config).items() if v == 'EUR']\nself.assertTrue(values)\nsetattr(config, values[0], 'USD')\nimportlib.reload(app)\nself.assertEqual(app.receipt(5), '5 USD')",
        ("config.py", "TAX = 21", "TAX = 21\nCURRENCY = 'EUR'"),
        ("return f'{amount}'", "return f'{amount} {config.CURRENCY}'"),
        extra={"config.py": "TAX = 21\n"},
    ),
    _task(
        "same-bug-twice",
        "multi",
        "Both read_name and read_city in app.py crash when the key is missing. They must return an empty string instead.",
        "def read_name(data):\n    return data['name'].strip()\n\n\ndef read_city(data):\n    return data['city'].strip()",
        "from app import read_city, read_name\nself.assertEqual((read_name({}), read_city({})), ('', ''))\nself.assertEqual(read_name({'name': ' Ana '}), 'Ana')\nself.assertEqual(read_city({'city': 'Lima '}), 'Lima')",
        ("data['name'].strip()", "data.get('name', '').strip()"),
        ("data['city'].strip()", "data.get('city', '').strip()"),
    ),
    _task(
        "extract",
        "multi",
        "The same tax calculation appears twice in app.py. Move it to one function called with_tax(price) and use it in both places.",
        "def book(price):\n    return round(price * 1.21, 2) + 1\n\n\ndef toy(price):\n    return round(price * 1.21, 2) + 2",
        "import app\nself.assertEqual((app.book(10), app.toy(10)), (13.1, 14.1))\nself.assertEqual(app.with_tax(100), 121)\napp.with_tax = lambda price: 0\nself.assertEqual((app.book(10), app.toy(10)), (1, 2))",
        (
            "def book(price):\n    return round(price * 1.21, 2) + 1",
            "def with_tax(price):\n    return round(price * 1.21, 2)\n\n\ndef book(price):\n    return with_tax(price) + 1",
        ),
        ("    return round(price * 1.21, 2) + 2", "    return with_tax(price) + 2"),
    ),
    # Find the right place without being told the file.
    _task(
        "locate-bug",
        "locate",
        "Free shipping should start at 40, not at 50.",
        "from shop import cost\n\n\ndef show(total):\n    return f'Shipping {cost(total)}'",
        "from shop import cost\nself.assertEqual([cost(n) for n in (39, 40, 50)], [6, 0, 0])",
        ("shop.py", ">= 50", ">= 40"),
        extra={
            "shop.py": "def cost(total):\n    return 0 if total >= 50 else 6\n",
            "users.py": "LIMIT = 50\n\n\ndef allowed(age):\n    return age < LIMIT\n",
            "report.py": "def title(name):\n    return name.title()\n",
        },
    ),
    _task(
        "locate-message",
        "locate",
        "Change the message shown when a password is too short to 'Use at least 12 characters', and require 12 characters.",
        "from accounts import problem\n\n\ndef register(name, password):\n    return problem(password) or f'Welcome {name}'",
        "from app import register\nself.assertEqual(register('Ana', 'x' * 11), 'Use at least 12 characters')\nself.assertEqual(register('Ana', 'x' * 12), 'Welcome Ana')",
        ("accounts.py", "len(password) < 8", "len(password) < 12"),
        ("accounts.py", "'Too short'", "'Use at least 12 characters'"),
        extra={
            "accounts.py": "def problem(password):\n    if len(password) < 8:\n        return 'Too short'\n    return ''\n",
            "messages.py": "SHORT = 'Title too short'\n",
        },
    ),
    # Keep everything that was not mentioned.
    _task(
        "keep-comment",
        "careful",
        "Change the timeout in app.py from 30 to 45. Do not change anything else, including comments.",
        "# Do not lower RETRIES. The server needs three.\nRETRIES = 3\nTIMEOUT = 30  # seconds\nDELAY = 30  # seconds",
        "text = open('app.py').read()\nself.assertEqual(text.strip(), '# Do not lower RETRIES. The server needs three.\\nRETRIES = 3\\nTIMEOUT = 45  # seconds\\nDELAY = 30  # seconds')",
        ("TIMEOUT = 30", "TIMEOUT = 45"),
    ),
    _task(
        "keep-input",
        "careful",
        "rank() in app.py must not modify the list it receives. The returned order stays the same.",
        "def rank(scores):\n    scores.sort(reverse=True)\n    return scores",
        "from app import rank\nvalues = [1, 3, 2]\nself.assertEqual(rank(values), [3, 2, 1])\nself.assertEqual(values, [1, 3, 2])",
        (
            "    scores.sort(reverse=True)\n    return scores",
            "    return sorted(scores, reverse=True)",
        ),
    ),
    # Requests in Spanish.
    _task(
        "es-agrega",
        "spanish",
        "Agrega a app.py una función es_palindromo(texto) que ignore mayúsculas y espacios.",
        "def invertir(texto):\n    return texto[::-1]",
        "from app import es_palindromo\nself.assertTrue(es_palindromo('Anita lava la tina'))\nself.assertFalse(es_palindromo('hola'))",
        (
            "    return texto[::-1]",
            "    return texto[::-1]\n\n\ndef es_palindromo(texto):\n    limpio = texto.replace(' ', '').lower()\n    return limpio == invertir(limpio)",
        ),
    ),
    _task(
        "es-valida",
        "spanish",
        "En app.py, edad_valida debe aceptar solo enteros entre 0 y 120, ambos incluidos. Cualquier otro tipo de dato devuelve False.",
        "def edad_valida(edad):\n    return edad > 0",
        "from app import edad_valida\nself.assertEqual([edad_valida(x) for x in (0, 120, 121, -1, '20', None, 3.5)], [True, True, False, False, False, False, False])",
        ("return edad > 0", "return type(edad) is int and 0 <= edad <= 120"),
    ),
    # Follow a small rule set.
    _task(
        "merge-ranges",
        "logic",
        "Implement merge(ranges) in app.py. It receives (start, end) pairs in any order and joins those that overlap or touch. Return sorted tuples.",
        "def merge(ranges):\n    raise NotImplementedError",
        "from app import merge\nself.assertEqual(merge([(5, 8), (1, 3), (2, 4), (8, 9)]), [(1, 4), (5, 9)])\nself.assertEqual(merge([]), [])\nself.assertEqual(merge([(1, 10), (2, 3)]), [(1, 10)])",
        (
            "    raise NotImplementedError",
            "    result = []\n    for start, end in sorted(ranges):\n        if result and start <= result[-1][1]:\n            result[-1] = (result[-1][0], max(end, result[-1][1]))\n        else:\n            result.append((start, end))\n    return result",
        ),
    ),
    _task(
        "parse-line",
        "logic",
        "Implement parse(line) in app.py for lines such as 'name = value'. Return a (name, value) tuple without outer spaces. Only the first = separates them. Return None for empty lines and lines that start with #.",
        "def parse(line):\n    raise NotImplementedError",
        "from app import parse\nself.assertEqual(parse(' a = b=c '), ('a', 'b=c'))\nself.assertIsNone(parse('  '))\nself.assertIsNone(parse('# a = b'))",
        (
            "    raise NotImplementedError",
            "    line = line.strip()\n    if not line or line.startswith('#'):\n        return None\n    name, _, value = line.partition('=')\n    return name.strip(), value.strip()",
        ),
    ),
    # Longer files and requests with several conditions.
    _task(
        "similar-blocks",
        "hard",
        "Only for Quito, packages over 20 must use extra = 7. The other cities stay the same.",
        ROUTES,
        "import app\nself.assertEqual(app.quito(30), 220)\nself.assertEqual(app.quito(20), 50)\nfor name in ('bogota', 'cusco', 'lima', 'santiago', 'sucre', 'tunja', 'valdivia'):\n    self.assertEqual(getattr(app, name)(30), 160)",
        (
            "def quito(weight):\n    base = 10\n    extra = 2\n    if weight > 20:\n        extra = 5",
            "def quito(weight):\n    base = 10\n    extra = 2\n    if weight > 20:\n        extra = 7",
        ),
    ),
    _task(
        "three-of-eight",
        "hard",
        "In app.py, change base from 10 to 15 for Lima, Sucre and Valdivia only.",
        ROUTES,
        "import app\nfor name in ('lima', 'sucre', 'valdivia'):\n    self.assertEqual(getattr(app, name)(1), 17)\nfor name in ('bogota', 'cusco', 'quito', 'santiago', 'tunja'):\n    self.assertEqual(getattr(app, name)(1), 12)",
        *(
            (f"def {n}(weight):\n    base = 10", f"def {n}(weight):\n    base = 15")
            for n in ("lima", "sucre", "valdivia")
        ),
    ),
    _task(
        "atomic-transfer",
        "hard",
        "Ledger.transfer in app.py loses money when the target account does not exist. It must raise ValueError and leave accounts and log exactly as they were. It must also reject amounts that are not positive.",
        LEDGER,
        "from app import Ledger\nbook = Ledger()\nbook.open('a', 10)\nbook.open('b')\nlog = list(book.log)\nfor target, amount in (('missing', 5), ('b', 0), ('b', -1), ('b', 11)):\n    with self.assertRaises(ValueError):\n        book.transfer('a', target, amount)\n    self.assertEqual((book.accounts, book.log), ({'a': 10, 'b': 0}, log))\nbook.transfer('a', 'b', 4)\nself.assertEqual(book.accounts, {'a': 6, 'b': 4})",
        (
            "        self.withdraw(source, amount)\n",
            "        if target not in self.accounts or amount <= 0:\n            raise ValueError('Invalid transfer')\n        self.withdraw(source, amount)\n",
        ),
    ),
    _task(
        "undo-log",
        "hard",
        "Add an undo() method to Ledger in app.py. It reverts the last log entry, removes it from log and returns True. It returns False when the log is empty. Undoing an open deletes the account.",
        LEDGER,
        "from app import Ledger\nbook = Ledger()\nself.assertFalse(book.undo())\nbook.open('a', 10)\nbook.deposit('a', 5)\nbook.withdraw('a', 3)\nself.assertTrue(book.undo())\nself.assertEqual(book.accounts, {'a': 15})\nself.assertTrue(book.undo())\nself.assertEqual(book.accounts, {'a': 10})\nself.assertTrue(book.undo())\nself.assertEqual((book.accounts, book.log), ({}, []))",
        (
            "        self.deposit(target, amount)\n",
            "        self.deposit(target, amount)\n\n    def undo(self):\n        if not self.log:\n            return False\n        action, name, amount = self.log.pop()\n        if action == 'open':\n            del self.accounts[name]\n        elif action == 'deposit':\n            self.accounts[name] -= amount\n        else:\n            self.accounts[name] += amount\n        return True\n",
        ),
    ),
    _task(
        "signature-change",
        "hard",
        "send() in mail.py must take a new required second argument called subject and return 'to|subject|body'. Update every caller so welcome uses 'Hello', reset uses 'Password' and alert uses 'Alert'.",
        "from mail import send\n\n\ndef welcome(user):\n    return send(user, 'Welcome')\n\n\ndef reset(user):\n    return send(user, 'Reset link')",
        "import app, jobs, mail\nself.assertEqual(mail.send('a', 'b', 'c'), 'a|b|c')\nself.assertEqual(app.welcome('x'), 'x|Hello|Welcome')\nself.assertEqual(app.reset('x'), 'x|Password|Reset link')\nself.assertEqual(jobs.alert('x', 'Disk'), 'x|Alert|Disk')\nwith self.assertRaises(TypeError):\n    mail.send('a', 'b')",
        (
            "mail.py",
            "def send(to, body):\n    return f'{to}|{body}'",
            "def send(to, subject, body):\n    return f'{to}|{subject}|{body}'",
        ),
        ("send(user, 'Welcome')", "send(user, 'Hello', 'Welcome')"),
        ("send(user, 'Reset link')", "send(user, 'Password', 'Reset link')"),
        ("jobs.py", "mail.send(user, text)", "mail.send(user, 'Alert', text)"),
        extra={
            "mail.py": "def send(to, body):\n    return f'{to}|{body}'\n",
            "jobs.py": "import mail\n\n\ndef alert(user, text):\n    return mail.send(user, text)\n",
        },
    ),
    _task(
        "symptom-only",
        "hard",
        "The report shows Ana twice when her name was typed as 'ana ' in one sale. Names must be grouped ignoring case and outer spaces, and shown with the first letter in upper case.",
        "from sales import load\nfrom totals import group\n\n\ndef report(lines):\n    return [f'{name}: {amount}' for name, amount in sorted(group(load(lines)).items())]",
        "from app import report\nself.assertEqual(report(['Ana,3', 'ana ,4', 'LUIS,1', ' luis,2']), ['Ana: 7', 'Luis: 3'])",
        (
            "sales.py",
            "        rows.append((name, int(amount)))",
            "        rows.append((name.strip().capitalize(), int(amount)))",
        ),
        extra={
            "sales.py": "def load(lines):\n    rows = []\n    for line in lines:\n        name, amount = line.split(',')\n        rows.append((name, int(amount)))\n    return rows\n",
            "totals.py": "def group(rows):\n    result = {}\n    for name, amount in rows:\n        result[name] = result.get(name, 0) + amount\n    return result\n",
        },
    ),
    _task(
        "build-order",
        "hard",
        "Implement order(needs) in app.py. needs maps each task to the tasks it needs first. Return every task once. Build the list one task at a time, always adding the alphabetically first task whose needs are already in the list. Tasks may appear only as a need. Raise ValueError when there is a cycle.",
        "def order(needs):\n    raise NotImplementedError",
        "from app import order\nself.assertEqual(order({'app': ['lib', 'css'], 'lib': ['core'], 'zip': []}), ['core', 'css', 'lib', 'app', 'zip'])\nself.assertEqual(order({}), [])\nwith self.assertRaises(ValueError):\n    order({'a': ['b'], 'b': ['a']})",
        (
            "    raise NotImplementedError",
            "    names = set(needs).union(*needs.values())\n    result = []\n    while names:\n        ready = sorted(n for n in names if all(d in result for d in needs.get(n, ())))\n        if not ready:\n            raise ValueError('Cycle')\n        result.append(ready[0])\n        names.remove(ready[0])\n    return result",
        ),
    ),
    _task(
        "calculator",
        "hard",
        "Implement calculate(text) in app.py for whole numbers with +, -, *, parentheses and spaces. Multiplication goes first and equal operators run from left to right. Do not use eval or exec.",
        "def calculate(text):\n    raise NotImplementedError",
        "import ast\nfrom app import calculate\nself.assertEqual([calculate(x) for x in ('2 + 3 * 4', '(2+3)*4', '10-3-2', '2*(3-(1+1))*5', '42')], [14, 20, 5, 10, 42])\nnames = {n.id for n in ast.walk(ast.parse(open('app.py').read())) if isinstance(n, ast.Name)}\nself.assertFalse(names & {'eval', 'exec'})",
        (
            "    raise NotImplementedError",
            "    items = list(text.replace(' ', ''))\n\n    def factor():\n        if items[0] == '(':\n            items.pop(0)\n            value = add()\n            items.pop(0)\n            return value\n        digits = ''\n        while items and items[0].isdigit():\n            digits += items.pop(0)\n        return int(digits)\n\n    def multiply():\n        value = factor()\n        while items and items[0] == '*':\n            items.pop(0)\n            value *= factor()\n        return value\n\n    def add():\n        value = multiply()\n        while items and items[0] in '+-':\n            value += multiply() if items.pop(0) == '+' else -multiply()\n        return value\n\n    return add()",
        ),
    ),
    _task(
        "quoted-fields",
        "hard",
        "Implement split(line) in app.py for one CSV line without importing csv. Commas inside double quotes do not separate fields, outer quotes are removed and two double quotes inside a quoted field mean one.",
        "def split(line):\n    raise NotImplementedError",
        "import ast\nfrom app import split\nself.assertEqual(split('a,\"b,c\",d'), ['a', 'b,c', 'd'])\nself.assertEqual(split('\"say \"\"hi\"\"\",,x'), ['say \"hi\"', '', 'x'])\nself.assertEqual(split(''), [''])\nfound = [n for n in ast.walk(ast.parse(open('app.py').read())) if isinstance(n, (ast.Import, ast.ImportFrom))]\nself.assertNotIn('csv', [a.name for n in found for a in n.names] + [getattr(n, 'module', '') for n in found])",
        (
            "    raise NotImplementedError",
            "    fields, field, quoted, i = [], '', False, 0\n    while i < len(line):\n        char = line[i]\n        if char == '\"' and quoted and line[i + 1 : i + 2] == '\"':\n            field += char\n            i += 1\n        elif char == '\"':\n            quoted = not quoted\n        elif char == ',' and not quoted:\n            fields.append(field)\n            field = ''\n        else:\n            field += char\n        i += 1\n    return [*fields, field]",
        ),
    ),
    _task(
        "es-reglas",
        "hard",
        "En app.py, precio debe cobrar 10 por entrada. Los menores de 12 pagan la mitad y los mayores de 64 pagan 7. Con 5 personas o más se descuenta el 10 % del total. Una lista vacía cuesta 0 y una edad negativa lanza ValueError.",
        "def precio(edades):\n    return 10 * len(edades)",
        "from app import precio\nself.assertEqual(precio([]), 0)\nself.assertEqual(precio([11, 12, 64, 65]), 32)\nself.assertAlmostEqual(precio([30] * 5), 45)\nwith self.assertRaises(ValueError):\n    precio([20, -1])",
        (
            "    return 10 * len(edades)",
            "    if any(edad < 0 for edad in edades):\n        raise ValueError('Edad inválida')\n    total = sum(5 if e < 12 else 7 if e > 64 else 10 for e in edades)\n    return total * 0.9 if len(edades) >= 5 else total",
        ),
    ),
)

SUITE = hashlib.sha256(
    json.dumps([astuple(task) for task in TASKS]).encode()
).hexdigest()[:12]
