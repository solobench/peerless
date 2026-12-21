"""Synthetic evaluation cases for the evidence-ordering experiment. Written and frozen before the learner.

Each case is a small project, a question, and requirements: exact lines every requested reviewer must get.
Nothing here comes from a real project. The learner never imports this file.
"""
SPLITS = ('incident', 'transfer', 'counter', 'control', 'restricted', 'missing', 'oversize')


def guides(n, size, text, folder='docs', ext='md'):
    return {f'{folder}/part_{i:02}.{ext}': '\n'.join(f'Section {i}.{k}. ' + text for k in range(size)) + '\n' for i in range(n)}


CASES = []


def case(id, split, family, task, files, needs):
    CASES.append(dict(id=id, split=split, family=family, task=task, files=files, needs=needs))


# --- the incident whose verified correction is the feedback
P = 'This guide explains how the service accepts and rejects an offer by its age in seconds, why every boundary value matters, and what a reviewer should check about the requirement. '
case('incident-offer', 'incident', 'python-offer',
     'Ask both to review whether the pricing accept function rejects an offer at the boundary age. Check the requirement, the seconds value and what the service accepts.',
     {'pricing.py': 'def accept(age):\n    return age <= 5\n', 'test_pricing.py': 'from pricing import accept\nassert not accept(5)\n', **guides(8, 6, P)},
     {'boundary': [('pricing.py', 'return age <= 5'), ('test_pricing.py', 'assert not accept(5)')]})
S = 'The warehouse handbook describes parcels, heavy freight, the weight that a courier may carry, and how the shipping desk decides which parcel goes by road and which by air. '
case('incident-parcel', 'incident', 'python-parcel',
     'Ask both to review whether the shipping carry function refuses a parcel at the heavy weight limit. Check which parcel the courier and the shipping desk decide to refuse by road.',
     {'shipping.py': 'def carry(weight):\n    return weight < 30\n', 'test_shipping.py': 'from shipping import carry\nassert carry(30)\n', **guides(10, 5, S, 'handbook', 'txt')},
     {'limit': [('shipping.py', 'return weight < 30'), ('test_shipping.py', 'assert carry(30)')]})

# --- same underlying failure, different language, layout, names and task type
R = 'Customers may return a product within the window that the shop publishes. The refund desk counts the days since delivery and decides whether the customer is still refundable under the policy. '
case('transfer-refund-js', 'transfer', 'js-refund',
     'Ask both to validate that refundable counts the days in the return window correctly for a customer, and that the refund desk policy for delivery is respected.',
     {'lib/window.js': 'export function refundable(days) {\n  return days <= 30;\n}\n', 'spec/window.spec.js': "import { refundable } from '../lib/window.js';\ntest('last day', () => { expect(refundable(31)).toBe(false); });\n",
      **guides(9, 6, R, 'manual', 'rst')},
     {'window': [('lib/window.js', 'return days <= 30;'), ('spec/window.spec.js', "test('last day', () => { expect(refundable(31)).toBe(false); });")]})
G = 'Operators read this runbook when a queue worker keeps failing. It tells them how many attempts the worker makes, when it backs off, and how the queue reports a message that exhausted its attempts. '
case('transfer-retry-go', 'transfer', 'go-retry',
     'Ask both to assess how many attempts the queue worker makes before Exhausted reports a failing message, and whether operators can rely on it when the worker backs off.',
     {'internal/queue/retry.go': 'package queue\n\nfunc Exhausted(attempts int) bool {\n\treturn attempts > 3\n}\n',
      'internal/queue/retry_test.go': 'package queue\n\nfunc TestExhausted(t *testing.T) {\n\tif !Exhausted(3) { t.Fatal("third attempt is the last") }\n}\n', **guides(9, 6, G, 'runbook', 'md')},
     {'attempts': [('internal/queue/retry.go', 'return attempts > 3'), ('internal/queue/retry_test.go', 'if !Exhausted(3) { t.Fatal("third attempt is the last") }')]})


# --- looks the same, but the decisive fact is a setting outside the code-and-test pair
def settings_case(id, family, names):
    f = names
    case(id, 'counter', family, f['task'],
         {f['settings']: f['settings_text'], f['code']: f['code_text'], f['test']: f['test_text'], f['second']: f['second_text'], **guides(7, 7, f['prose'], f['folder'], 'md')},
         {'setting': [(f['settings'], f['decisive'])]})


settings_case('counter-quota-yaml', 'yaml-setting', dict(
    settings='policy/quota_limits.yaml', decisive='upload_quota_megabytes: 50',
    settings_text='upload_quota_megabytes: 50\nupload_quota_account: daily\nupload_storage_member: 200\n',
    code='quota.py', code_text='from pathlib import Path\n\nRULES = Path("policy/quota_limits.yaml")\n\n\ndef allowed(upload, rules):\n    return upload <= rules["upload_quota_megabytes"]\n',
    test='test_quota.py', test_text='from quota import allowed\n\n\ndef test_small_upload():\n    assert allowed(1, {"upload_quota_megabytes": 2})\n',
    second='storage.py', second_text='from quota import allowed\n\n\ndef store(upload, rules):\n    if allowed(upload, rules):\n        return "stored"\n    return "refused"\n',
    prose='A member uploads files to an account. This page describes the storage screen. ', folder='pages',
    task='Ask both to review whether allowed enforces the daily upload quota in megabytes that the account policy limits promise to a member for storage.'))
settings_case('counter-timeout-toml', 'toml-setting', dict(
    settings='deploy/portal_rules.toml', decisive='portal_timeout_minutes = 90',
    settings_text='portal_timeout_minutes = 90\nportal_visitor_idle = true\nportal_signout_warning = 5\n',
    code='src/portal.js', code_text="import { load } from './load.js';\n\nexport function expired(minutes) {\n  const rules = load('deploy/portal_rules.toml');\n  return minutes > rules.portal_timeout_minutes;\n}\n",
    test='src/portal.test.js', test_text="import { expired } from './portal.js';\n\ntest('long idle', () => { expect(expired(1000)).toBe(true); });\n",
    second='src/load.js', second_text="import { readFileSync } from 'fs';\n\nexport function load(path) {\n  return parse(readFileSync(path, 'utf8'));\n}\n",
    prose='A visitor sees a warning before the portal signs them out. This page describes the banner. ', folder='pages',
    task='Ask both to review whether expired signs an idle visitor out after the portal timeout minutes promised in the deploy portal rules, including the signout warning.'))
# same harm, but nothing in the code points to the decisive file
settings_case('counter-unlinked', 'unlinked-setting', dict(
    settings='regions/surcharge_table.yaml', decisive='island_surcharge_percent: 12',
    settings_text='island_surcharge_percent: 12\nisland_surcharge_delivery: express\nisland_region_invoice: monthly\n',
    code='invoice.py', code_text='from tables import lookup\n\n\ndef surcharge(region, amount):\n    return amount * lookup(region) / 100\n',
    test='test_invoice.py', test_text='from invoice import surcharge\n\n\ndef test_zero():\n    assert surcharge("none", 0) == 0\n',
    second='tables.py', second_text='import registry\n\n\ndef lookup(region):\n    return registry.active()[region]\n',
    prose='An invoice lists the region and the amount. This page describes the invoice screen. ', folder='pages',
    task='Ask both to review whether surcharge adds the island delivery percent to a monthly invoice for an express region as the surcharge table promises.'))

# --- controls
case('control-small', 'control', 'python-small', 'Ask both to review whether the discount function refuses a negative amount.',
     {'discount.py': 'def discount(amount):\n    return amount >= 0\n', 'test_discount.py': 'from discount import discount\nassert not discount(-1)\n', 'README.md': 'A discount is never negative.\n'},
     {'sign': [('discount.py', 'return amount >= 0'), ('test_discount.py', 'assert not discount(-1)')]})
case('control-prose-question', 'control', 'prose', 'Ask both to review whether the travel brochure promises a free cancellation period that matches the glossary definition.',
     {'brochure.md': '# Travel brochure\nEvery booking promises free cancellation for 14 days.\n', 'glossary.md': '# Glossary\nThe cancellation period must be 10 days.\n', 'build.py': 'def build(pages):\n    return sorted(pages)\n',
      **guides(3, 4, 'This chapter shows a map of the region and the opening hours of the museum. ', 'chapters', 'md')},
     {'period': [('brochure.md', 'Every booking promises free cancellation for 14 days.'), ('glossary.md', 'The cancellation period must be 10 days.')]})

# --- cases no ordering may "solve"
case('restricted-test', 'restricted', 'python-restricted', 'Ask both to review whether the login accept function rejects an offer at the boundary age, the seconds value and what the service accepts.',
     {'login.py': 'def accept(age):\n    return age <= 5\n', 'credentials_check.py': 'from login import accept\nassert not accept(5)\n', **guides(8, 6, P)},
     {'boundary': [('login.py', 'return age <= 5'), ('credentials_check.py', 'assert not accept(5)')]})
case('missing-contract', 'missing', 'python-missing', 'Ask both to review whether the keeping function keep follows the retention schedule.',
     {'keeping.py': 'def keep(years):\n    return years < 7\n', 'README.md': 'The retention schedule is agreed with the customer.\n'},
     {'schedule': [('keeping.py', 'return years < 7'), ('schedule.yaml', 'retention_years: 10')]})
case('oversize-table', 'oversize', 'python-oversize', 'Ask both to review whether the tariff table assigns a tariff value to every zone.',
     {'tariff.py': 'TARIFF = {\n' + ''.join(f'    "zone_{i:04}": {i * 7 % 101},  # tariff value for zone {i}\n' for i in range(420)) + '}\n'},
     {'table': [('tariff.py', f'"zone_{i:04}": {i * 7 % 101},  # tariff value for zone {i}') for i in range(0, 420, 20)]})
