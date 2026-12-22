"""A review of a change leaves files out. These changes each break another file, and that line must still reach the reviewer.

Every case has six files that import the changed one without using what changed. In most cases the file that breaks is long
enough not to be picked for being small. The first 19 were written by someone who looked for ways to lose the bug.
"""
import json, unittest
from test_staged import Repo


def noise(imp,n=6,ext='py'):
    """Files that import the changed one and use something else from it. They should stay out."""
    if ext == 'py': return {f'app/by{i}.py':f'import {imp}\n\ndef report_{i}(rows):\n    """Report {i}."""\n    return {imp}.helper_a(rows) + {i}\n' for i in range(n)}
    return {f'app/by{i}.js':f"import {{ helperA }} from './{imp}'\nexport function report{i}(rows) {{\n  return helperA(rows) + {i}\n}}\n" for i in range(n)}
H='def helper_a(rows):\n    return len(rows)\n\n'
C={}
def case(n,files,path,old,new,need,imp,ext='py',**more):
    C[n]=(noise(imp,ext=ext)|files,path,old,new,need)
case('1 signature, caller breaks',{'app/billing.py':H+'def charge_card(amount, currency):\n    return amount, currency\n','app/checkout.py':'from app import billing\n\ndef checkout(cart):\n    return billing.charge_card(cart.total, "EUR")\n'},'app/billing.py','amount, currency):','amount, account, currency):','billing.charge_card(cart.total','billing')
case('1b signature over several lines',{'app/billing.py':H+'def charge_card(\n    amount,\n    currency="EUR",\n    retries=3,\n):\n    return amount, currency, retries\n','app/checkout.py':'from app import billing\n\ndef checkout(cart):\n    return billing.charge_card(cart.total, "USD", 5)\n'},'app/billing.py','    retries=3,\n','    timeout=30,\n    retries=3,\n','billing.charge_card(cart.total','billing')
case('1c short function name',{'app/billing.py':H+'def tax(amount, rate):\n    return amount * rate\n','app/checkout.py':'from app import billing\n\ndef checkout(cart):\n    """Total the cart for the customer and add what the state wants."""\n    subtotal = cart.total\n    return subtotal + billing.tax(subtotal, 0.2)\n'},'app/billing.py','amount, rate):','rate, amount, places):','billing.tax(subtotal','billing')
case('1d constructor',{'app/billing.py':H+'class Invoice:\n    def __init__(self, amount, currency):\n        self.amount = amount\n','app/checkout.py':'from app import billing\n\ndef checkout(cart):\n    """Total the cart for the customer and add what the state wants from us."""\n    return billing.Invoice(cart.total, "EUR")\n'},'app/billing.py','amount, currency):','amount, account, currency):','billing.Invoice(cart.total','billing')
case('2 renamed constant',{'app/limits.py':H+'MAX_UPLOAD = 100\n','app/upload.py':'from app import limits\n\ndef accept(size):\n    return size <= limits.MAX_UPLOAD\n'},'app/limits.py','MAX_UPLOAD','UPLOAD_LIMIT','limits.MAX_UPLOAD','limits')
case('2b constant value, seen through a function',{'app/limits.py':H+'UPLOAD_CAP = 100\n\ndef allowed(size):\n    return size <= UPLOAD_CAP\n','app/upload.py':'from app import limits\n\ndef accept(blob):\n    """Blobs of exactly one hundred are promised to customers in the contract."""\n    assert limits.allowed(100)\n    return limits.allowed(len(blob))\n'},'app/limits.py','UPLOAD_CAP = 100','UPLOAD_CAP = 99','assert limits.allowed(100)','limits')
case('3 method through an object',{'app/store.py':H+'class Ledger:\n    def append_row(self, row):\n        return True\n','app/writer.py':'def write(ledger, row):\n    if not ledger.append_row(row):\n        raise ValueError("lost")\n','app/wire.py':'from app import store\nLEDGER = store.Ledger()\n'},'app/store.py','return True','return None','if not ledger.append_row','store')
case('4 changed default',{'app/fetching.py':H+'def fetch_page(url, retry=True):\n    return url, retry\n','app/pay.py':'from app import fetching\n\ndef pay_once(url):\n    return fetching.fetch_page(url)\n'},'app/fetching.py','retry=True','retry=False','fetching.fetch_page(url)','fetching')
case('5 changed return type',{'app/users.py':H+'def find_user(key):\n    found = {"id": key}\n    return found\n','app/view.py':'from app import users\n\ndef show(key):\n    """Show one person on the page with the name that was entered at sign-up."""\n    return users.find_user(key)["id"]\n'},'app/users.py','    return found','    return [found]','users.find_user(key)["id"]','users')
case('5b return type, a bystander uses the local name',{'app/users.py':H+'def find_user(key):\n    found = {"id": key}\n    return found\n','app/by9.py':'from app import users\n\ndef lost(rows):\n    found = users.helper_a(rows)\n    return found\n','app/view.py':'from app import users\n\ndef show(key):\n    return users.find_user(key)["id"]\n'},'app/users.py','    return found','    return [found]','users.find_user(key)["id"]','users')
case('6 re-export',{'app/core.py':H+'def price_of(item):\n    return item.price\n','app/__init__.py':'from .core import price_of\n','shop/page.py':'from app import price_of\n\ndef label(item):\n    return "%.2f" % price_of(item)\n'},'app/core.py','return item.price','return str(item.price)','"%.2f" % price_of(item)','core')
case('6b re-export under another name',{'app/core.py':H+'def price_of(item):\n    return item.price\n','app/api.py':'from .core import price_of as cost\n','shop/page.py':'from app.api import cost\n\ndef label(item):\n    return "%.2f" % cost(item)\n'},'app/core.py','return item.price','return str(item.price)','"%.2f" % cost(item)','core')
JS='export function helperA(rows) {\n  return rows.length\n}\n'
case('7 JavaScript named export',{'app/money.js':JS+'export function formatMoney(cents) {\n  return cents / 100\n}\n','app/cart.js':"import { formatMoney } from './money'\nexport const total = (c) => formatMoney(c.cents).toFixed(2)\n"},'app/money.js','return cents / 100','return `${cents / 100}`','formatMoney(c.cents).toFixed','money','js')
case('7b TypeScript class method, object field',{'app/money.js':JS,'app/visit.ts':'export class Visit {\n  expiresAt(user: string) {\n    const stamp = Date.now()\n    return stamp\n  }\n}\n','app/guard.ts':"import { Visit } from './visit'\nexport function alive(s: Visit) {\n  return s.expiresAt('x') > Date.now()\n}\n"},'app/visit.ts','    return stamp','    return new Date(stamp).toISOString()',"s.expiresAt('x') > Date.now()",'money','js')
case('7c default export, other local name',{'app/money.js':JS+'export default function formatMoney(cents) {\n  return cents / 100\n}\n','app/cart.js':"import fmt from './money'\nexport const total = (c) => fmt(c.cents).toFixed(2)\n"},'app/money.js','return cents / 100','return `${cents / 100}`','fmt(c.cents).toFixed','money','js')
case('8 config key used as a string',{'app/settings.json':'{\n  "retry_limit": 3,\n  "region": "eu"\n}\n','app/other.py':H,'app/client.py':'import json\n\ndef tries(conf):\n    return conf["retry_limit"] + 1\n'},'app/settings.json','"retry_limit": 3','"max_retries": 3','conf["retry_limit"]','other')
case('9 deleted function still used',{'app/tools.py':H+'def slugify(title):\n    return title.lower()\n\ndef keep(x):\n    return x\n','app/post.py':'from app import tools\n\ndef url(post):\n    return "/" + tools.slugify(post.title)\n'},'app/tools.py','def slugify(title):\n    return title.lower()\n\n','','tools.slugify(post.title)','tools')
case('10 test pins the old rule',{'app/rules.py':H+'def is_expired(now, end):\n    return now >= end\n','tests/test_rules.py':'from app import rules\n\ndef test_end_is_expired():\n    assert rules.is_expired(5, 5)\n'},'app/rules.py','now >= end','now > end','assert rules.is_expired(5, 5)','rules')
case('10b private helper, test calls the public function',{'app/rules.py':H+'def _round_cents(x):\n    return round(x)\n\ndef invoice_total(rows):\n    return _round_cents(sum(rows))\n','tests/test_rules.py':'from app import rules\n\ndef test_half_cent_goes_to_the_customer_as_the_contract_says_and_never_to_us():\n    """The amount is rounded, never cut."""\n    assert rules.invoice_total([1.4, 1.4]) == 3\n'},'app/rules.py','return round(x)','return int(x)','rules.invoice_total([1.4','rules')

L='    """This one is long enough, so that it is not among the three smallest files that go along anyway."""\n    first = 1\n    second = 2\n'
case('h1 body after a signature over several lines',{'app/bill.py':H+'def charge(\n    amount,\n    currency,\n):\n    total = amount\n    return total\n','app/shop.py':'from app import bill\n\ndef buy(c):\n'+L+'    return bill.charge(c, "EUR") + 1\n'},'app/bill.py','    return total','    return str(total)','bill.charge(c, "EUR") + 1','bill')
case('h2 attribute of a class',{'app/conf.py':H+'class Limits:\n    uploads = 5\n    other = 1\n','app/shop.py':'from app import conf\n\ndef buy(c):\n'+L+'    return c < conf.Limits.uploads\n'},'app/conf.py','uploads = 5','uploads = None','c < conf.Limits.uploads','conf')
case('h3 private helper two steps away',{'app/bill.py':H+'def _a(x):\n    return x\n\ndef _b(x):\n    return _a(x)\n\ndef total_of(x):\n    return _b(x)\n','app/shop.py':'from app import bill\n\ndef buy(c):\n'+L+'    return bill.total_of(c) + 1\n'},'app/bill.py','def _a(x):\n    return x','def _a(x):\n    return str(x)','bill.total_of(c) + 1','bill')
case('h4 key of a returned dict',{'app/user.py':H+'def load_user(i):\n    return {"mail": i, "id": 1}\n','app/shop.py':'from app import user\n\ndef buy(c):\n'+L+'    return user.load_user(c)["mail"]\n'},'app/user.py','"mail": i','"email": i','user.load_user(c)["mail"]','user')
case('h5 require in CommonJS',{'app/money.js':JS+'function cents(x) {\n  return x * 100\n}\nmodule.exports = cents\n','app/cart.js':"const toCents = require('./money')\n// this file is a little longer than the others\n// so it is not picked for being small\n// one more line\n// and another\nmodule.exports.total = (c) => toCents(c.price) + 1\n"},'app/money.js','return x * 100','return String(x * 100)','toCents(c.price) + 1','money','js')
case('h6 key in a YAML file',{'app/other.py':H,'conf/app.yaml':'server:\n  retry_limit: 3\n  region: eu\n','app/client.py':'def tries(conf):\n    return conf["server"]["retry_limit"] + 1\n'},'conf/app.yaml','retry_limit: 3','max_retries: 3','["retry_limit"] + 1','other')
case('h7 exception that is renamed',{'app/errs.py':H+'class CardDeclined(Exception):\n    pass\n','app/shop.py':'from app import errs\n\ndef buy(c):\n'+L+'    try:\n        return c()\n    except errs.CardDeclined:\n        return None\n'},'app/errs.py','CardDeclined','PaymentDeclined','except errs.CardDeclined','errs')
case('h8 common method name',{'app/store.py':H+'class Book:\n    def save(self, row):\n        return True\n','app/shop.py':'from app import store\n\ndef buy(c):\n'+L+'    return store.Book().save(c) is True\n'},'app/store.py','return True','return 1','store.Book().save(c) is True','store')
case('h9 field of a dataclass',{'app/model.py':'from dataclasses import dataclass\n'+H+'@dataclass\nclass Order:\n    amount: int\n    tax: int\n','app/shop.py':'from app import model\n\ndef buy(c):\n'+L+'    return model.Order(c, 3)\n'},'app/model.py','    amount: int\n    tax: int','    tax: int\n    amount: int','model.Order(c, 3)','model')
case('h10 inner function',{'app/bill.py':H+'def rounding(mode):\n    def inner(x):\n        return round(x)\n    return inner\n','app/shop.py':'from app import bill\n\ndef buy(c):\n'+L+'    return bill.rounding("up")(c)\n'},'app/bill.py','return round(x)','return str(x)','bill.rounding("up")(c)','bill')
case('h11 only the decorator changes',{'app/bill.py':'import functools\n'+H+'@functools.lru_cache\ndef rate_of(day):\n    return day\n','app/shop.py':'from app import bill\n\ndef buy(c):\n'+L+'    return bill.rate_of([c])\n'},'app/bill.py','@functools.lru_cache\n','@functools.cache\n','bill.rate_of([c])','bill')
case('h12 TypeScript interface field',{'app/money.js':JS,'app/types.ts':'export interface Session {\n  user: string\n  expires: number\n}\n','app/guard.ts':"import { Session } from './types'\nexport function alive(s: Session) {\n  // longer than the smallest files, so that only the name can find it\n  // line two\n  // line three\n  return s.expires > Date.now()\n}\n"},'app/types.ts','expires: number','expires: string','return s.expires > Date.now()','money','js')
case('h13 star import',{'app/limits.py':H+'TOP_SPEED = 100\n','app/shop.py':'from app.limits import *\n\ndef buy(c):\n'+L+'    return c <= TOP_SPEED\n'},'app/limits.py','TOP_SPEED = 100','TOP_SPEED = "100"','c <= TOP_SPEED','limits')
case('h14 value deep in a nested constant',{'app/plans.py':H+'PLANS = {\n    "free": {\n        "seats": 1,\n    },\n}\n','app/shop.py':'from app import plans\n\ndef buy(c):\n'+L+'    return c <= plans.PLANS["free"]["seats"]\n'},'app/plans.py','"seats": 1','"seats": None','plans.PLANS["free"]["seats"]','plans')


class Selection(Repo):
    def look(self, name):
        files, path, old, new, need = C[name]
        for k, v in files.items(): f = self.r / k; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(v)
        self.g('add', '.'); self.g('commit', '-qm', 'base'); self.assertIn(old, files[path]); (self.r / path).write_text(files[path].replace(old, new)); self.g('add', '.')
        sent, q = self.review(scope='staged'); shown = {b['path']: '\n'.join(b['lines']) for b in sent[0]['evidence']['excerpts']}; breaks = next(k for k, v in files.items() if need in v)
        self.assertIn(need, shown.get(breaks, ''), f'{name}: the reviewer cannot see {breaks}, only {sorted(shown)}'); return shown, sent[0], q

    def test_bystanders_stay_out_and_are_named(self):
        shown, sent, q = self.look('1 signature, caller breaks'); self.assertEqual(sorted(shown), ['app/billing.py', 'app/checkout.py'])
        self.assertEqual(sent['brief']['left_out'], 6); self.assertIn('6 files are linked to the change', ' '.join(self.s.view(self.r, 'claude', q['job'], 'detail')['notices']))


def one(name): return lambda self: self.look(name)
for n in C: setattr(Selection, 'test_' + ''.join(x if x.isalnum() else '_' for x in n), one(n))


if __name__ == '__main__': unittest.main()
