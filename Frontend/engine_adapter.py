"""Translate the real IngrediWise pipeline into the existing browser API schema."""
from __future__ import annotations

import base64
import binascii
import re

from ingrediwise import config, llm
from ingrediwise.backup_pipeline import InputError
from ingrediwise.schemas import Profile
from ingrediwise.tools.rules import allergy_hits, prefix_hits

PICKS = {'tree_nuts':'tree_nut:all','fragrance':'fragrance','peanut':'peanut',
         'coconut':'tree_nut:coconut','shea':'tree_nut:shea','argan':'tree_nut:argan'}


def _profile(picks):
    return Profile(allergies=[PICKS[p] for p in picks if p!='fragrance'],
                   sensitivities=['fragrance'] if 'fragrance' in picks else [],
                   confirmed_by_user=True)


def _photo(data):
    if not isinstance(data,str) or not re.match(r'^data:image/(jpeg|png|webp);base64,',data):
        raise InputError('Upload a JPEG, PNG or WebP ingredient photo.')
    try:
        return base64.b64decode(data.split(',',1)[1],validate=True)
    except (ValueError,binascii.Error) as exc:
        raise InputError('The image data is invalid. Please upload the photo again.') from exc


def scan(allergies,custom,category,ingredients=None,barcode=None,photo=None,name=None):
    if sum(bool(x) for x in [ingredients,barcode,photo])!=1:
        return {'error':'cant_verify','message':'Provide exactly one ingredient list, barcode or label photo.'}
    try:
        if config.MODE=='agents':
            from ingrediwise import graph as engine
        elif config.MODE=='backup':
            from ingrediwise import backup_pipeline as engine
        else:
            raise InputError('MODE must be backup or agents. Restart the server after changing it.')
        profile=_profile(allergies)
        result=engine.run(profile,text=ingredients or None,barcode=barcode or None,
                          image=_photo(photo) if photo else None,
                          category='food' if category=='food' else 'cosmetic',
                          name=name or None,profile_name='browser-session',photo_only=bool(photo))
        if result.product.needs_photo or result.product.needs_confirmation:
            raise InputError('The exact product label could not be verified. Upload its ingredient panel.')
    except (InputError,llm.LLMUnavailable) as exc:
        return {'error':'cant_verify','message':str(exc)}
    matches=[]
    hit=set()
    for flag in result.report.flags:
        tags=flag.ingredient.tags
        for pick in allergies:
            tag=PICKS[pick]
            matched=any(prefix_hits(tag,t) if pick=='fragrance' else allergy_hits(tag,t) for t in tags)
            if not matched: continue
            hit.add(pick)
            sources=[{'label':'Ingredient reference','url':flag.source_url}] if flag.source_url else []
            matches.append({'status':'contains' if flag.level=='confirmed' else 'uncertain',
                            'ingredient':flag.ingredient.raw,'allergy':pick,
                            'source_name':flag.ingredient.common_name,'note':flag.reason,
                            'explanation':flag.reason,'explanation_is_ai':flag.origin=='verifier',
                            'sources':sources})
    warnings=list(dict.fromkeys(result.product.warnings+result.banners))
    # Preserve raw printed declarations rather than converting them into absence claims.
    for text in [result.product.ingredients_text,result.product.traces_text]:
        warnings.extend(m.group(0).strip() for m in re.finditer(r'\b(?:may contain|contains)\s*:[^.\n]*|\bmay contain\b[^.\n]*',text,re.I))
    unknown=result.report.unknowns
    if config.MODE=='agents' and config.LLM_PROVIDER!='ollama':
        warnings.append('Cloud mode sends this label and selected allergy profile to the configured model provider. Use synthetic profiles for experiments.')
    elif photo and result.product.source=='photo-llm':
        if any(entry.provider not in {None,'ollama'} for entry in result.log):
            warnings.append('This label photo was sent to a cloud reader. Allergy matching ran locally.')
    return {'demo':False,'product':{'name':result.product.name or 'Label photo'},'matches':matches,
            'no_match':[p for p in allergies if p not in hit] if not unknown and not result.product.warnings else [],
            'unsupported':list(custom),'warnings':list(dict.fromkeys(warnings)),'unknown':unknown,
            'engine':{'mode':result.mode,'provider':config.LLM_PROVIDER if config.MODE=='agents' else None,
                      'source':result.product.source,'totals':result.totals()}}


def ask(question,result):
    q=question.casefold()
    for match in (result or {}).get('matches',[]):
        terms=[match.get('ingredient') or '',match.get('source_name') or '']
        if any(t and t.casefold() in q for t in terms) and match.get('explanation'):
            return {'answer':match['explanation'],'kind':'ai' if match.get('explanation_is_ai') else 'list'}
    return {'answer':'I can explain the ingredient matches in this scan. Tap a highlighted ingredient or include its exact name in your question.','kind':'fixed'}
