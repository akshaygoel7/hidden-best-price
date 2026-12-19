#!/usr/bin/env python3
"""Build a self-contained static demo (docs/index.html) for GitHub Pages.

The hosted page reuses the exact same UI, the same sample feed, the same
Gemini extractions (taken from data/extract_cache.json, produced by the live
backend) and a JS port of the deterministic pricing engine.  The live server
(app.py) calls Gemini at request time; the static page is a faithful snapshot.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "static" / "index.html"
DATA = json.loads((ROOT / "data" / "offers.json").read_text())
CACHE = json.loads((ROOT / "data" / "extract_cache.json").read_text())

by_offer, by_text = {}, {}
for o in DATA["offers"]:
    h = hashlib.sha1(o["offer_text"].encode()).hexdigest()[:16]
    if h in CACHE:
        by_offer[o["id"]] = CACHE[h]
        by_text[o["offer_text"]] = CACHE[h]

EMBED = {
    "products": DATA["products"],
    "offers": DATA["offers"],
    "extract_by_offer": by_offer,
    "extract_by_text": by_text,
    "model": "gemini-3.5-flash",
}

JS_ENGINE = r"""
<script>
window.__STATIC__ = true;
const __E__ = __EMBED_JSON__;

function _norm(s){ return String(s||'').trim().toLowerCase().replace(/\s+/g,' '); }
function _exclHits(exclusions, productName){
  const pn = _norm(productName);
  const stop = new Set(['products','product','orders','order','applicable','valid','items']);
  const hits = [];
  for(const e of (exclusions||[])){
    const toks = _norm(e).split(/[^a-z0-9]+/).filter(w=>w.length>3 && !stop.has(w));
    if(toks.length && toks.some(t=>pn.includes(t))) hits.push(e);
  }
  return hits;
}
function _summ(o, item){
  const bt = _norm(o.benefit_type), v = Number(o.benefit_value||0), unit = _norm(o.benefit_unit), cap = Number(o.max_benefit||0);
  let amt = unit==='percent' ? (v+'%') : ('₹'+Math.round(v).toLocaleString('en-IN'));
  if(cap) amt += ' (max ₹'+Math.round(cap).toLocaleString('en-IN')+')';
  const bits=[];
  if(bt==='bank_offer') bits.push(((o.bank||'?')+' '+(o.card_type||'')+' card offer: '+amt+' instant discount').replace(/\s+/g,' '));
  else if(bt==='coupon') bits.push('Coupon: '+amt+' off');
  else if(bt==='voucher') bits.push('Voucher: '+amt+' off');
  else if(bt==='cashback') bits.push('Cashback '+amt+' (post-purchase, not instant)');
  else if(bt==='exchange_bonus') bits.push('Exchange bonus '+amt);
  else if(bt==='instant_discount') bits.push('Instant discount '+amt);
  else bits.push('No offer');
  if(o.min_spend) bits.push('min spend ₹'+Math.round(Number(o.min_spend)).toLocaleString('en-IN'));
  if(o.new_user_only) bits.push('new users only');
  if(o.exclusions && o.exclusions.length) bits.push('excludes '+o.exclusions.join(', '));
  if(o.clubbable) bits.push('clubbable');
  else if(bt!=='cashback' && bt!=='none') bits.push('not clubbable');
  return item.retailer+': '+bits.join('; ');
}
function evaluateOffer(offer, item, product, ctx){
  const price = Number(item.listed_price);
  const checks=[]; const chk=(n,ok,d)=>{checks.push({check:n, ok:!!ok, detail:d});};
  const btype=_norm(offer.benefit_type)||'none';
  const val=Number(offer.benefit_value||0), unit=_norm(offer.benefit_unit)||'amount', cap=Number(offer.max_benefit||0), minSpend=Number(offer.min_spend||0);
  const bank=_norm(offer.bank), card=_norm(offer.card_type), pay=_norm(offer.payment_method);
  const newOnly=!!offer.new_user_only, exclusions=offer.exclusions||[];
  let eligible=true; const reasons=[];
  if(btype==='none'||val<=0){ eligible=false; reasons.push('No parseable numeric offer in the listing text'); }
  if(minSpend && price<minSpend){ eligible=false; reasons.push('Cart ₹'+Math.round(price).toLocaleString('en-IN')+' is below the minimum spend ₹'+Math.round(minSpend).toLocaleString('en-IN')); }
  chk('minimum spend', !(minSpend && price<minSpend), minSpend?('₹'+Math.round(minSpend).toLocaleString('en-IN')+' required'):'no minimum spend');
  const hits=_exclHits(exclusions, product.name);
  chk('exclusions', hits.length===0, hits.length?('excluded: '+hits.join(', ')):'no exclusion applies');
  if(hits.length){ eligible=false; reasons.push('Excluded for this product: '+hits.join(', ')); }
  if(bank){
    const ebank=_norm(bank.replace(/\bbank\b/g,' ')), ubank=_norm(ctx.bank);
    const bankOk=!!ubank && ubank!=='none' && (ebank===ubank||ubank.includes(ebank)||ebank.includes(ubank));
    chk('bank', bankOk, 'requires '+ebank.toUpperCase()+' card');
    if(!bankOk){ eligible=false; reasons.push('Needs a '+ebank.toUpperCase()+' bank card (you selected: '+(ctx.bank||'none')+')'); }
  }
  if(card==='credit'||card==='debit'){
    const cardOk=_norm(ctx.card)===card; chk('card type', cardOk, 'requires '+card+' card');
    if(!cardOk){ eligible=false; reasons.push('Needs a '+card+' card (you selected: '+(ctx.card||'none')+')'); }
  }
  if(btype==='bank_offer' && _norm(ctx.card)==='none'){ eligible=false; reasons.push('Bank offers need a bank card in your context'); }
  if(newOnly){ const ok=!!ctx.new_user; chk('new user', ok, 'new users / first order only'); if(!ok){eligible=false; reasons.push('New-user-only offer');} }
  if(pay==='upi'||pay==='wallet'||pay==='card'){
    const ok=_norm(ctx.payment)==='any' || _norm(ctx.payment)===pay || (pay==='wallet' && _norm(ctx.payment)==='paytm_wallet');
    chk('payment method', ok, 'requires '+pay);
    if(!ok){ eligible=false; reasons.push('Needs payment via '+pay.toUpperCase()+' (you selected: '+(ctx.payment||'any')+')'); }
  }
  if(btype==='exchange_bonus'){ const ok=!!ctx.exchange; chk('exchange', ok, 'exchange bonus needs an old device'); if(!ok){eligible=false; reasons.push("Exchange bonus needs an exchange device (toggle 'Exchange' on)");} }
  let benefit=0, cashback=0; const steps=[];
  if(eligible && btype!=='cashback'){
    if(unit==='percent'){ const raw=price*val/100; benefit=(cap>0)?Math.min(raw,cap):raw; steps.push(val+'% of ₹'+Math.round(price).toLocaleString('en-IN')+' = ₹'+Math.round(raw).toLocaleString('en-IN')+(cap>0&&raw>cap?', capped at ₹'+Math.round(cap).toLocaleString('en-IN'):'')); }
    else { benefit=val; steps.push('Flat discount ₹'+Math.round(val).toLocaleString('en-IN')); }
    benefit=Math.min(benefit, price);
  }
  if(eligible && btype==='cashback'){
    if(unit==='percent'){ const raw=price*val/100; cashback=(cap>0)?Math.min(raw,cap):raw; steps.push('Cashback '+val+'% of ₹'+Math.round(price).toLocaleString('en-IN')+' = ₹'+Math.round(raw).toLocaleString('en-IN')+(cap>0&&raw>cap?', capped at ₹'+Math.round(cap).toLocaleString('en-IN'):'')); }
    else { cashback=val; steps.push('Cashback ₹'+Math.round(val).toLocaleString('en-IN')); }
    cashback=Math.min(cashback, price);
  }
  let payable=price-benefit, effective=payable-cashback;
  if(!eligible){ payable=price; effective=price; benefit=0; cashback=0; }
  return {offer_id:item.id, retailer:item.retailer, url:item.url, listed_price:price, payable_now:payable, instant_discount:benefit, cashback:cashback, effective_price:effective, total_saving:price-effective, eligible:eligible, benefit_type:btype, structured_offer:offer, checks:checks, reasons_not_applied:reasons, breakdown:eligible?steps:[], confidence:offer.confidence||'low', valid_until:offer.valid_until||'', summary:_summ(offer,item), source_updated:item.source_updated||'sample feed (illustrative)'};
}
function parseQueryLocal(q){
  const t=_norm(q);
  let category='other';
  if(/iphone|galaxy|samsung|phone|smartphone/.test(t)) category='smartphone';
  else if(/headphone|xm5|sony|audio|earbud/.test(t)) category='headphones';
  else if(/\btv\b|television|led|lcd/.test(t)) category='television';
  return {product:q, keywords:t.split(/\s+/).filter(Boolean), category:category, confidence:'high'};
}
function matchProductLocal(parsed){
  const stop=new Set(['the','and','for','with','price','best','latest']);
  const q=new Set();
  [parsed.product, ...(parsed.keywords||[]), parsed.category].forEach(src=>{ _norm(src).split(/[^a-z0-9]+/).forEach(t=>{ if(t.length>2 && !stop.has(t)) q.add(t); }); });
  let best=null, bestScore=-1;
  for(const p of __E__.products){
    const toks=new Set();
    [p.name, p.category, ...(p.aliases||[])].forEach(src=>{ _norm(src).split(/[^a-z0-9]+/).forEach(t=>{ if(t.length>2) toks.add(t); }); });
    let score=0; q.forEach(t=>{ if(toks.has(t)) score++; });
    if(score>bestScore){ best=p; bestScore=score; }
  }
  return {product:best, score:bestScore};
}
function localExtract(text){ return __E__.extract_by_text[text] || __E__.extract_by_text[text.trim()] || null; }
function localSearch(p){
  const q=p.q, ctx={bank:(p.bank||'none').toLowerCase(), card:(p.card||'none').toLowerCase(), payment:(p.payment||'any').toLowerCase(), new_user:(p.new_user==='1'||p.new_user==='true'), exchange:(p.exchange==='1'||p.exchange==='true')};
  const parsed=parseQueryLocal(q);
  const m=matchProductLocal(parsed);
  const product=m.product;
  const results=[];
  for(const item of __E__.offers){
    if(item.product_id!==product.id) continue;
    const extracted=__E__.extract_by_offer[item.id];
    if(!extracted) continue;
    const ev=evaluateOffer(extracted, item, product, ctx);
    ev.raw_offer_text=item.offer_text;
    results.push(ev);
  }
  results.sort((a,b)=>((a.eligible?0:1)-(b.eligible?0:1)) || (a.payable_now-b.payable_now) || (a.effective_price-b.effective_price));
  const winner=results.length && results[0].eligible ? results[0].offer_id : null;
  results.forEach(r=>{ r.is_winner=(r.offer_id===winner); });
  const highest=Math.max(0, ...results.map(r=>r.listed_price));
  const best=results[0]||null;
  const headline=(best && best.eligible) ? (best.retailer+' is ₹'+Math.round(highest-best.effective_price).toLocaleString('en-IN')+' cheaper than the highest listed price after eligible offers') : 'No eligible offer found for this context';
  return {query:q, parsed_query:parsed, matched_product:{id:product.id, name:product.name, match_score:m.score}, context:ctx, results:results, winner_offer_id:winner, headline:headline, generated_at:new Date().toISOString().slice(0,19)+'Z', model:__E__.model+ ' (static snapshot)'};
}
</script>
"""


def main():
    html = SRC.read_text()
    engine = JS_ENGINE.replace("__EMBED_JSON__", json.dumps(EMBED).replace("</", "<\\/"))

    # banner on static page
    html = html.replace(
        '<div class="wrap">',
        '<div class="wrap">\n  <div class="panel" style="border-color:rgba(245,166,35,.5); margin-top:0; margin-bottom:14px; padding:12px 16px;"><span class="badge w">STATIC DEMO</span> <span class="meta" style="margin-left:8px;">This GitHub Pages snapshot runs the same pricing engine in your browser using Gemini extractions cached at build time. The full backend in the repo calls Gemini 3.5 Flash live for every new offer text.</span></div>',
        1,
    )

    old_search = """    const r = await fetch('/api/search?' + p.toString());
    const d = await r.json();
    if(!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    render(d);"""
    new_search = """    if(window.__STATIC__){ render(localSearch(Object.fromEntries(p))); return; }
    const r = await fetch('/api/search?' + p.toString());
    const d = await r.json();
    if(!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    render(d);"""
    assert old_search in html, "search block not found"
    html = html.replace(old_search, new_search, 1)

    old_extract = """    const r = await fetch('/api/extract', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text})});
    const d = await r.json();
    if(!r.ok) throw new Error(d.error || ('HTTP ' + r.status));"""
    new_extract = """    let d;
    if(window.__STATIC__){
      const hit = localExtract(text);
      if(!hit) throw new Error('Static demo: this text is not in the pre-extracted cache. Run the local server (python3 app.py) for live Gemini extraction.');
      d = {extraction: hit};
    } else {
      const r = await fetch('/api/extract', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text})});
      d = await r.json();
      if(!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    }"""
    assert old_extract in html, "extract block not found"
    html = html.replace(old_extract, new_extract, 1)

    # inject engine before the main script tag
    marker = "<script>\nconst $ = id => document.getElementById(id);"
    assert marker in html, "main script marker not found"
    html = html.replace(marker, engine + marker, 1)

    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print("wrote", out, len(html), "bytes;", len(by_offer), "cached extractions embedded")


if __name__ == "__main__":
    main()
