# Doğrulama kaydı — 26 Ekim 2026

## Tamamlanan kontroller

- Python 3.12.14 üzerinde gerçek Newspaper4k 0.9.6 ve Trafilatura 2.3.1 paketleri kuruldu.
- Tam test paketi: **67 test geçti**, 1,95 saniye. Süre yalnızca bu test çalışmasına aittir; canlı haber çıkarma performans ölçümü değildir.
- API testleri FastAPI TestClient, gerçek ayrı parser süreci ve gerçek çıkarım kütüphaneleriyle çalıştırıldı. Haber indirme kısmı bu entegrasyon testlerinde kontrollü HTML yanıtıyla değiştirildi.
- Newspaper4k başarısında ikinci motorun çağrılmaması; exception, boş/kısa gövdede fallback; iki motorun başarısızlığında HTTP 422; API anahtarı, hatalar, eşzamanlılık sınırı ve yanıt şeması doğrulandı.
- İki gerçek çıkarıcı da özgün Türkçe HTML fixture'ının son paragrafını korudu; menü, yan panel ve yorum işaretlerini dışarıda bıraktı. Bu testler sırasında ağ bağlantısı girişimleri yasaklandı.
- Yayın ve güncelleme tarihinin ayrılması, saat dilimi/gün hassasiyeti ve ilgili haberin microdata tarihinin yanlış seçilmemesi regresyon testleriyle kontrol edildi.
- İndirici testlerinde özel ağ hedefleri, DNS cevapları, yönlendirmeler, boyut/zaman sınırları, sıkıştırılmış yanıtlar ve HTML türü kontrol edildi. Gerçek aiohttp connector katmanında özel IP'ye çözümlenen bir alan adı bağlantıdan önce reddedildi.
- Ruff: tüm kontroller geçti. Python compileall ve pip check başarılı.
- Compose YAML, Postman koleksiyonu ve örnek JSON dosyaları ayrıştırıldı.
- 52 runtime ve 61 test bağımlılığı, sürüm ve hash değerleriyle kilitlendi.
- Dockerfile'daki resmî Python imajının etiketi, digest değeri ve platform manifesti Docker Registry üzerinden doğrulandı.

## Gerçek haber HTML'i üzerinde kontrol

[TRT Haber örneği](https://www.trthaber.com/haber/turkiye/istanbulda-hava-kirliligi-artti-en-yuksek-olcum-sultangazide-960987.html), bu çalışma ortamının desteklediği ağ aktarımıyla indirildi ve Newspaper4k çıkarımından geçirildi:

- Başlık, açıklama, görsel ve metin alanları dolu döndü.
- Metin: 5.504 karakter, 779 kelime.
- Yayın tarihi: `2026-10-23T12:04:00+03:00`.

Bu tek örnek, bütün haber sitelerinin veya bu haberin her paragrafının eksiksiz çıkarıldığını kanıtlamaz. Haber HTML'i ve haberin tam metni dağıtım paketine eklenmedi; örnek JSON dosyaları özgün sentetik test metninden üretildi.

## Ortam nedeniyle tamamlanamayan kontroller

- Bu ortamda Docker CLI/daemon bulunmadığından image build ve container çalıştırma testi yapılamadı. Dockerfile ve Compose tanımı hazırdır; hedef sunucuda `docker compose up -d --build` ile çalıştırılır.
- Uygulamanın doğrudan ağ indiricisi, bu ortamda canlı siteler için `ClientConnectorDNSError` / `gaierror -3` aldı. Dolayısıyla gerçek URL → uygulamanın kendi indiricisi → API akışının canlı uçtan uca testi tamamlanmadı. Yukarıdaki gerçek haber kontrolü indiriciyi atlayıp önceden alınmış HTML üzerinde yapıldı; DNS veya TLS doğrulaması gevşetilmedi.
- .NET SDK bulunmadığından C# istemci örneği derlenmedi.

## Test uyarıları

Testler iki bağımlılık uyarısı verdi: Newspaper4k'nin isteğe bağlı NLTK özellikleri kurulu değil; Starlette test istemcisi httpx yerine gelecekte httpx2 kullanılmasını öneriyor. Test başarısızlığı oluşmadı. Haber metni çıkarımı NLP/özetleme modülünü kullanmaz.

## Hedef sunucuda son kontrol

```bash
docker compose up -d --build
docker compose ps
curl --fail-with-body http://127.0.0.1:8000/health
```

Ardından `/docs` veya Postman koleksiyonundan gerçek haber URL'lerini gönder. Container içinde aynı testleri çalıştırmak için:

```bash
docker build --target test -t news-extractor-api:test .
```
