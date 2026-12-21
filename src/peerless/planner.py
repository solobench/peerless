"""Classify the user's instruction only. Local and extraction routes never imply an independent verdict."""
import re
from . import routing
from .evidence import PROVIDERS, Refused

def classify(task,caller,mode='auto',peer='',debate=False,fix=False,quant=False,scope='project',requested='auto'):
    routing.check_task(task)
    test=lambda pat:bool(re.search(pat,task,re.I))
    mode,why=routing.route(task,mode,quant)
    names={'codex':'codex','claude':'claude(?: code)?','antigravity':'(?:antigravity|agy)'}
    named=[p for p,rx in names.items() if p!=caller and test(r'\b(?:ask|from|only|by|using|with)\s+'+rx+r'\b|\b'+rx+r'\s+(?:only|to review)\b')]
    debate=debate or mode=='council' and why in ('explicit','task override') or test(r'\b(?:debate|cross[- ]exam\w*|challenge (?:my|our|the)|disagreements?)\b') and not test(r'\b(?:no|without|skip) (?:a )?debate\b')
    both=bool(test(r'\b(?:ask both|both (?:peers|reviewers|models|of them)|other two|three[- ]way|dual review|independent reviews|all three|two peers)\b') or len(named)>1 or requested=='both')
    if not peer and len(named)==1 and not both:peer=named[0]
    if both and peer:raise Refused('conflicting named and dual participants')
    if requested not in ('auto','both','single'):raise Refused('invalid participation')
    hard=bool(routing.math_part(task))
    critical=bool(hard or quant or routing.COUNCIL.search(task) or test(r'\b(?:critical|cross[- ](?:component|service)|data integrity|financial (?:correctness|calculation)|migration\w*|irreversible|corruption|production outage|safety|security audit|ledger|oms)\b'))
    explicit=bool(both or peer or debate or fix or requested=='single' or test(r'\b(?:review\w*|audit|second opinion|assess|validate|investigate)\b'))
    intent='review'
    if not explicit and not hard:
        if test(r'\b(?:summari[sz]e|summary|extract\w*|read|compare versions|digest|index)\b'):intent='extract'
        elif test(r'\b(?:locate|find|where|show|count|lookup|list|what is|get value|diff)\b'):intent='lookup'
        elif test(r'\b(?:explain|propose|format\w*|fix|rename|change|simplify|rewrite)\b'):intent='coordinator'
    if intent!='review':
        debate=False
        if why not in ('explicit','task override'):mode,why='quick','local or lightweight task'
    other=[p for p in PROVIDERS if p!=caller]
    if peer and peer not in other:raise Refused('invalid named peer')
    single=bool(peer or requested=='single' and not both and not debate and not critical and not fix)
    dual=not single and (both or critical or debate or fix)
    if intent!='review':seats=[];route='extraction' if intent=='extract' else 'local'
    else:
        seats=[peer] if peer else other if dual else [other[0]]
        route='debate' if debate or fix else 'critical' if critical else 'dual' if dual else 'single'
    tier='reading' if intent=='extract' else 'local' if intent!='review' else 'complex' if critical or mode in ('deep','council') or routing.DEEP.search(re.sub(r'\b(?:debate|adversarial)\b','',task,flags=re.I)) or test(r'\bcomplex\b') else 'bounded'
    domain=next((key for key,pat in [
        ('quant',r'quant|statistic|estimator|financial|probability|trading|benchmark|time series'),
        ('architecture',r'\bapi\b|architecture|migration|interface'),
        ('creative',r'script|creative|design brief|video|scene|story|transcript|screenplay'),
        ('document',r'paper|document|research|article|essay|report'),
        ('code',r'code|bug|diff|debug|function|method|fix|implementation|test|boundary') ] if test(pat)),'other')
    reasons={'local':'The coordinator can use local evidence without a model call.',
             'extraction':'Try local extraction first, using one lightweight reader only for a genuine gap.',
             'single':'Obtain one independent review of the bounded contract.',
             'dual':'The user requested both independent reviewers.',
             'critical':'Consequential work requires independent checks of the decisive evidence.',
             'debate':'Reserve independent opinions and the requested challenge or correction checks.'}
    return dict(intent=intent,route=route,reason=reasons[route] if not peer else 'Keep the explicitly named independent reviewer.',mode=mode,mode_reason=why,
        impact='critical' if critical else 'ordinary',reversibility='coordinator patch only' if fix else 'read only',
        scope=scope,gaps=[],fresh=bool(test(r'\b(?:fresh|independent|again|latest|new|recheck)\b') or intent=='review'),
        peers=seats,peer=peer,choose_one=bool(route=='single' and not peer),debate=bool(debate),tier=tier,domain=domain,
        reader_effort='medium' if test('ambiguous extraction|conflicting definitions') else 'low')

CHECKS={'quant':'Check units and dates, splits, feature timing, missing outcomes, fees, benchmark equivalence and leakage. Recompute one example independently.',
 'architecture':'Trace interfaces, lifecycle, migration and failure recovery. Compare alternatives under identical load and compatibility constraints.',
 'creative':'Use the brief, quoted text, timecodes and scene or layout metadata. Text alone cannot establish visual or audio quality.',
 'document':'Check exact claims, quotations, dates, tables, section citations and missing qualifications.',
 'code':'Trace a concrete failure path through definitions, callers and tests. Give affected versions and a minimal regression.',
 'other':'Identify the artifact, audience, intended outcome and concrete acceptance check. State access gaps.'}
