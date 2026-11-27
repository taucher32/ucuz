# Hybrid cache-aside + arka plan yenileme (provider veri katmani)

## Context

Mevcut yapi her aramada saglayiciya (Trendyol/Getir/Migros/Yemeksepeti) canli istek
atip kisa TTL cache kullaniyor. Kullanici buyumesi planlaniyor; saglayici istek hacmi
artinca rate-limit/ban riski buyuyor. Fiyat tazeligi icin dakika-saat gecikme kabul
edilebilir.

## Options

Custom scraper (mevcut, canli + TTL cache); periyodik File/DB Crawl (arka plan job,
API hep storage'dan okur); Hybrid cache-aside + arka plan yenileme
(stale-while-revalidate).

## Decision

Hybrid: istek gelince cache'ten don, TTL dolmussa arka planda yenile.

## Rationale

Canli scraper kullanici artinca saglayiciya dogrudan yuk bindiriyor, en zayif halka.
Salt periyodik crawl basit ama sabit araliga kilitli; hybrid, cache-aside + arka plan
refresh ile ayni korumayi (saglayici yuku kullanicidan bagimsiz) saglarken ilk istekte
bile hizli cevap verir. Ek karmasiklik (refresh kilidi, atomik yazim) bu projede
Supabase zaten var oldugu icin kabul edilebilir.

## Consequences

- Key basina refresh single-flight (lock) gerekli, yoksa thundering herd olusur.
- Refresh basarisizliginda max-stale-age siniri konmali, yoksa stale veri sonsuza dek
  servis edilir.
- Refresh yazimi atomik olmali (swap), kismi/yarim veri cache'e yazilmamali.
