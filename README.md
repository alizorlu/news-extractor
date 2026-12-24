# News Extractor API

Haber URL'sinden **başlık, açıklama, ana görsel URL'si, yayın tarihi ve haber metni** çıkaran Docker servisi. Önce **Newspaper4k** çalışır. Çıkarım hata verirse, boş kalırsa veya belirlenen uzunluk koşullarını karşılamazsa aynı HTML üzerinde önce varsa siteye özel kural, ardından gerekirse Trafilatura denenir.

Servis, Brand724 gibi bir .NET uygulamasından HTTP ile çağrılabilir. Harici bir veri çıkarma API'si veya yapay zekâ API anahtarı gerektirmez. Bu paket kendi sunucunda çalıştırman ve hedef haber sitelerinde değerlendirmen için hazırlanmıştır; her site üzerinde eksiksiz sonuç garantisi vermez.

## Kurum haberleri

`GET /kurumlar` desteklenen tüm kurumları listeler. Haber sitelerine istek yapmaz. `items` içinde her kurumun `name` (adı), `slug` (kısa adı), `endpoint` (çağrılacak yol), `sources` (resmî liste adresleri), `perSource` (liste başına sınır) ve `limit` (toplam sınır) alanları vardır. `API_KEY` tanımlıysa tüm kurum isteklerine `X-API-Key` başlığını ekleyin.

```bash
curl 'http://127.0.0.1:8000/kurumlar'
curl 'http://127.0.0.1:8000/kurumlar/iletisimbaskanligi'
curl 'http://127.0.0.1:8000/kurumlar/tbmm'
```

### Kurum adresleri ve kayıt sayıları

Tüm adresler `GET` ile çağrılır; parametre gerekmez. Güncel kayıtlar önce her listeden ayrı seçilir, sonra birleştirilip aynı URL'ye sahip kayıtlar tekilleştirilir.

- `/kurumlar/iletisimbaskanligi` — [İletişim Başkanlığı](https://www.iletisim.gov.tr/turkce/haberler), 5 haber.
- `/kurumlar/cumhurbaskanligi` — [Cumhurbaşkanlığı](https://www.tccb.gov.tr/haberler/), 5 haber.
- `/kurumlar/tbmm` — Milletvekili, komisyon, yasama, Meclis ve Meclis Başkanı listelerinden 2'şer, toplam 10 haber.
- `/kurumlar/afad` — [AFAD](https://www.afad.gov.tr/haberler), 5 haber.
- `/kurumlar/btk` — [BTK](https://www.btk.gov.tr/haberler), 5 haber.
- `/kurumlar/rekabet` — [Rekabet Kurumu](https://www.rekabet.gov.tr/tr/Haberler), 5 haber.
- `/kurumlar/epdk` — [EPDK](https://www.epdk.gov.tr/Detay/Icerik/2-0-2/haberler), 5 haber.
- `/kurumlar/rtuk` — RTÜK haberleri, duyuruları ve basın açıklamalarından 3'er, toplam 9 kayıt.
- `/kurumlar/kvkk` — Veri ihlali bildirimleri, duyurular ve etkinliklerden 3'er, toplam 9 kayıt.
- `/kurumlar/anasayasa` — Anayasa Mahkemesi faaliyetleri, bireysel başvuru ve norm denetimi basın duyurularından 3'er, toplam 9 kayıt.
- `/kurumlar/yargitay` — Haberler ve duyurulardan 4'er, toplam 8 kayıt.
- `/kurumlar/danistay` — Haberler, güncel kararlar ve duyurulardan 3'er, toplam 9 kayıt.
- `/kurumlar/sayistay` — [Sayıştay](https://www.sayistay.gov.tr/Duyuru), 3 duyuru.
- `/kurumlar/yok` — YÖK haberleri ve duyurularından 3'er, toplam 6 kayıt.
- `/kurumlar/osym` — ÖSYM haberleri ve basın duyuruları birleştirilerek en yeni 3 kayıt.
- `/kurumlar/tubitak` — TÜBİTAK haberleri ve duyurularından 3'er, toplam 6 kayıt.
- `/kurumlar/who` — [Dünya Sağlık Örgütü](https://www.who.int/news), 5 haber (İngilizce).

### Kurum haber yanıtı

`count` dönen kayıt sayısını, `items` en yeniden eskiye sıralanmış haberleri içerir. Tarih ve saat eşitse kaynak sırası korunur. Her haberin alanları:

- `title`: Haber başlığı.
- `publishDate`: Yayın tarihi (`YYYY-MM-DD`). YÖK'te yıl için detay sayfasındaki güncelleme tarihi kullanılır.
- `content`: Haber metni. Doğrudan PDF olan kayıtlarda ilk 50 sayfadan en fazla 1 MB düz metin okunur. Metin alınamazsa varsa Danıştay'ın karar özeti kullanılır.
- `image`: Ana görselin URL'si. Detayda yoksa listedeki görsel, o da yoksa `null` döner.
- `url`: Kurumun haber detay sayfası veya PDF bağlantısı.
- `sourceUrl`: Birden çok listesi olan kurumlarda kaydın alındığı kategori adresi.

WHO ve Danıştay için sitenin kullandığı resmî JSON akışları okunur. Tam sonuçlar işlem başına 30 saniye önbellekte tutulur. Bir kategori veya haber okunamazsa alınabilen kayıtlar döner; bu yüzden `count` sınırın altında kalabilir. Hiçbir kayıt alınamazsa `502`, zaman aşımında `504`, servis kapasitesi doluysa `503` döner.

AFAD ve KVKK için mevcut GlobalSign ara sertifikası, Anayasa Mahkemesi için [GlobalSign GCC R6 AlphaSSL CA 2025](https://secure.globalsign.com/cacert/gsgccr6alphasslca2025.crt) kullanılır. Alan adı ve sistem köküne kadar sertifika doğrulaması açıktır.

## Kulüp haberleri

`GET /kulupler` desteklenen 17 kulübü, haber adreslerini (`endpoint`), resmî kaynaklarını (`sources`), kategori başına (`perSource`) ve toplam (`limit`) kayıt sınırlarını listeler. `API_KEY` tanımlıysa `X-API-Key` başlığını ekleyin.

```bash
curl 'http://127.0.0.1:8000/kulupler'
curl 'http://127.0.0.1:8000/kulupler/galatasaray'
```

Tüm adresler parametresiz `GET` ile çağrılır. Aksi belirtilmedikçe son **5 haber** alınır.

- `/kulupler/fenerbahce` — [Fenerbahçe](https://www.fenerbahce.org/haberler)
- `/kulupler/besiktas` — [Beşiktaş](https://bjk.com.tr/tr/haber_listesi/100/0)
- `/kulupler/trabzonspor` — [Trabzonspor](https://www.trabzonspor.org.tr/tr/haberler)
- `/kulupler/istanbulbasaksehir` — [İstanbul Başakşehir](https://ibfk.com.tr/haberler)
- `/kulupler/samsunspor` — [Samsunspor](https://www.samsunspor.org.tr/kategori/haberler/)
- `/kulupler/konyaspor` — [Konyaspor](https://www.konyaspor.org.tr/haberler)
- `/kulupler/goztepespor` — Göztepe: genel ve futbol listelerinden 3'er, toplam 6 haber.
- `/kulupler/antalyaspor` — [Antalyaspor](https://www.antalyaspor.com.tr/tr/futbol-haberleri)
- `/kulupler/eyupspor` — [Eyüpspor](https://www.eyupspor.org.tr/haberler) (sitenin resmî JSON akışı)
- `/kulupler/galatasaray` — Galatasaray: futbol, futbol takımı, futbol akademisi, kulüp ve GS Sportif A.Ş. listelerinden 2'şer, toplam 10 haber.
- `/kulupler/alanyaspor` — [Alanyaspor](https://www.alanyaspor.org.tr/haberler)
- `/kulupler/caykurrizespor` — [Çaykur Rizespor](https://www.caykurrizespor.org.tr/haberler)
- `/kulupler/gaziantepfutbolkulubu` — [Gaziantep Futbol Kulübü](https://www.gaziantepfk.org/haberler)
- `/kulupler/sivasspor` — [Sivasspor](https://sivasspor.org.tr/haberler)
- `/kulupler/kocaelispor` — [Kocaelispor](https://kocaelispor.com.tr/haberler)
- `/kulupler/genclerbirligi` — [Gençlerbirliği](https://genclerbirligi.org.tr/haberler)
- `/kulupler/amed` — [Amedspor](https://www.amedspor.com.tr/news)

Yanıtta `success`, `count` ve `items` bulunur. Haberler en yeniden eskiye sıralanır. Her kayıtta `title`, `publishDate` (`YYYY-MM-DD`), `content`, `image` (URL veya `null`) ve `url` vardır. Göztepe ve Galatasaray'da `sourceUrl` kategori adresini gösterir. Antalyaspor'da yalnızca görsel yayımlanmışsa `content` boş ve `contentSource` değeri `image_only` olur. Galatasaray'ın detay sayfası teknik hata gösterdiğinde liste özeti kullanılırsa `contentSource` değeri `listing_summary` olur.

Kategorilerden ayrı ayrı seçim yapılır, aynı URL bir kez döner. Tekrarlar veya okunamayan haberler nedeniyle `count` sınırın altında kalabilir. Tam sonuçlar 30 saniye önbelleğe alınır. Hiç haber okunamazsa `502`, zaman aşımında `504`, kapasite dolduğunda `503` döner. Fenerbahçe, Beşiktaş ve Trabzonspor siteleri sunucudan erişimi engelleyebilir. Kaynak `403` verdiğinde ve haber alınamadığında API `502` ile `detail.code: source_blocked` ve `detail.upstreamStatus: 403` döndürür.

## Holding haberleri

`GET /holdingler` veya `GET /holdingler/` desteklenen 15 holdingi, her birinin `endpoint` ve `sources` adreslerini ve kayıt sınırlarını listeler. `API_KEY` tanımlıysa `X-API-Key` başlığı gerekir.

```bash
curl 'http://127.0.0.1:8000/holdingler'
curl 'http://127.0.0.1:8000/holdingler/koc'
curl 'http://127.0.0.1:8000/holdingler/oyak'
```

Aşağıdaki adreslerin her biri parametresiz `GET` ile **en yeni 3 haberi** veya basın bültenini getirir:

- `/holdingler/anadolugrubu` — [Anadolu Grubu](https://www.anadolugroup.com/medya-merkezi/anadoludan-haberler)
- `/holdingler/sabancı` (veya `/holdingler/sabanci`) — [Sabancı Holding](https://www.sabanci.com/tr/medya/basin-liste/basin-bultenleri/53/0/0)
- `/holdingler/koc` — [Koç Holding](https://www.koc.com.tr/medya-merkezi/haberler)
- `/holdingler/yıldız` (veya `/holdingler/yildiz`) — [Yıldız Holding](https://yildizholding.com.tr/medya-merkezi/basin-bultenleri/)
- `/holdingler/borusan` — [Borusan](https://www.borusan.com/haberler)
- `/holdingler/enka` — [ENKA](https://www.enka.com/tr/hakkimizda/enka-haberler/)
- `/holdingler/kibar` — [Kibar Holding](https://www.kibar.com/tr-tr/medya-merkezi/basin-bultenleri)
- `/holdingler/oyak` — [OYAK’tan Haberler](https://www.oyak.com.tr/cms/api/haberler?p=1&s=17&cat=oyak-tan-haberler&l=tr) ve [Şirketlerden Haberler](https://www.oyak.com.tr/cms/api/haberler?p=1&s=17&cat=sirketlerden-haberler&l=tr) birleştirilir. Aynı URL bir kez sayılır ve toplam 3 kayıt döner.
- `/holdingler/tekfen` — [Tekfen Holding](https://www.tekfen.com.tr/haberler)
- `/holdingler/alarko` — [Alarko Holding](https://www.alarko.com.tr/basin/alarkodan-haberler/)
- `/holdingler/dogan` — [Doğan Holding](https://www.doganholding.com.tr/haberler-ve-bultenler/haberler-ve-bultenler/)
- `/holdingler/calik` — [Çalık Holding](https://calik.com/haberler)
- `/holdingler/ronesans` — [Rönesans Holding](https://ronesans.com/haberler)
- `/holdingler/sanko` — [SANKO Holding](https://sanko.com.tr/medya-merkezi/)
- `/holdingler/yasar` — [Yaşar Holding](https://www.yasar.com.tr/tr/medya/liste/Basin-Bultenleri/43/0/0)

Yanıt `success`, `count` ve `items` alanlarını içerir. Her haberin `title`, `publishDate`, `content`, `image` (görsel yoksa `null`) ve `url` alanları vardır. OYAK'ta `sourceUrl` kaydın geldiği listeyi gösterir. Tarih `YYYY-MM-DD` biçimindedir. Borusan ve Kibar yalnızca ay ve yıl yayımladığından bu iki kaynakta `YYYY-MM` döner; aynı aydaki haberler kaynak sırasını korur.

Tam sonuçlar 30 saniye önbellekte tutulur. Bazı detaylar okunamazsa yalnızca alınabilen haberler döner. Hiçbir kayıt okunamazsa `502`, zaman aşımında `504`, kapasite dolduğunda `503` döner. Anadolu Grubu için servisteki GlobalSign GCC R46 OV TLS CA 2025 ara sertifikası kullanılır; alan adı ve sistem köküne kadar zincir doğrulaması açıktır.

## Banka haberleri

`GET /bankalar` haber kaynaklarını, `GET /kampanya/bankalar` banka kampanyası kaynaklarını listeler. `GET /kampanya` tüm kategorilerdeki kampanya kaynaklarını döndürür. Bu dizinler `endpoint`, `sources`, `perSource` ve `limit` bilgilerini içerir. Tüm yollar `GET` ile çağrılır. `API_KEY` tanımlıysa `X-API-Key` başlığını ekleyin.

- `/bankalar/ziraat` — [Basın bültenlerinden](https://www.ziraatbank.com.tr/tr/bankamiz/basin-odasi/basin-bultenleri) 2 ve [güncel duyurulardan](https://www.ziraatbank.com.tr/tr/bankamiz/ziraatten-duyurular/duyurular) 2 kayıt. PDF bültenlerin metni `content` içinde döner. Yayın tarihi belirtilmeyen duyurularda `publishDate` değeri `null` olur; ödeme takvimindeki tarihler yayın tarihi sayılmaz.
- `/bankalar/halkbank` — [Haberler ve Duyurular](https://www.halkbank.com.tr/tr/bankamiz/bizi-taniyin/haberler-ve-duyurular) sayfasındaki son 3 kayıt.

Yanıt `success`, `count` ve `items` içerir. Haber alanları: `title`, `publishDate`, `content`, `image`, `url`. Ziraat'te `sourceUrl` kaydın hangi listeden geldiğini gösterir.

## Banka kampanyaları

```bash
curl 'http://127.0.0.1:8000/bankalar/ziraat'
curl 'http://127.0.0.1:8000/kampanya/bankalar'
curl 'http://127.0.0.1:8000/kampanya/bankalar/vakifbank'
```

- `/kampanya/bankalar/vakifbank` — VakıfBank ticari ve bireysel listeleri birleştirilir, aynı URL bir kez sayılır ve toplam 3 kampanya döner. `sourceUrl` kaynak listeyi gösterir.
- `/kampanya/bankalar/ziraatdinamik` — [Ziraat Dinamik](https://www.ziraatdinamik.com.tr/tr/kendim-icin/kampanyalar), 2 kampanya.
- `/kampanya/bankalar/ziraat` — [Ziraat Süper Platform](https://www.ziraatbank.com.tr/tr/super-platform), 2 kampanya.
- `/kampanya/bankalar/ziraatkatilim` — [Ziraat Katılım kart kampanyaları](https://www.ziraatkatilim.com.tr/kart-kampanyalari), 3 kampanya.
- `/kampanya/bankalar/vakifkatilim` — [Vakıf Katılım](https://www.vakifkatilim.com.tr/tr/kendim-icin/kampanyalar), 3 kampanya.
- `/kampanya/bankalar/emlakkatilim` — [Emlak Katılım](https://www.emlakkatilim.com.tr/tr/bireysel/kampanyalar), 3 kampanya.
- `/kampanya/bankalar/alternatifbank` — [Alternatif Bank](https://www.alternatifbank.com.tr/kampanyalar), 3 kampanya. Servis bankanın herkese açık liste sorgusunu oturum çerezi olmadan gönderir.

Her kampanya `title`, `content`, `image`, `url`, `startDate` ve `endDate` alanlarıyla döner. Geçerlilik tarihleri `YYYY-MM-DD` biçimindedir. Kaynak bir tarihi veya görseli vermiyorsa ilgili alan `null` olur. Emlak Katılım'da liste ve kampanya koşulları farklı bitiş tarihleri verirse `endDate` koşullardaki, `listedEndDate` listedeki tarihtir.

Kampanyalar bilinen başlangıç tarihine göre yeniden eskiye sıralanır. VakıfBank'ta her listeden ilk 6, Vakıf Katılım ve Ziraat Katılım'da ilk 9 kartın detayları karşılaştırılır. Ziraat ve Ziraat Dinamik'te en yüksek kayıt numaraları, Alternatif Bank'ta `orderDate`, Emlak Katılım'da güncel kart sırası kullanılır. Kaynağın tamamı taranmadığından öne çıkarılmış kampanyalar seçimi etkileyebilir.

Tam sonuçlar 30 saniye önbelleğe alınır. Tekil haber veya kampanya okunamazsa `count` sınırın altında kalabilir. Hiç kayıt alınamazsa `502`, zaman aşımında `504`, kapasite dolduğunda `503` döner.

## Alışveriş kampanyaları

`GET /kampanya/alisveris` alışveriş kaynaklarını listeler. `GET /kampanya/alisveris/a101`, [A101 Kapıda](https://www.a101.com.tr/kapida/kampanyalar), [A101 Ekstra](https://www.a101.com.tr/kampanyalar) ve [A101 Pati](https://www.a101.com.tr/pati/kampanyalar) listelerini birleştirir.

```bash
curl 'http://127.0.0.1:8000/kampanya/alisveris/a101'
```

Her listeden en fazla 6 adayın detayları karşılaştırılır. Aynı kampanya URL'si bir kez sayılır ve en yeni **toplam 3 kampanya** döner. Başlangıç tarihi bilinenler önce, yeniden eskiye sıralanır. Aynı tarihli veya tarihsiz kayıtlarda kaynak sırası korunur. Her kayıtta `title`, `content`, `url`, `image`, `sourceUrl`, `startDate` ve `endDate` alanları vardır. Kaynakta bulunmayan tarihler ve görseller `null` döner.

A101 sunucu isteklerinde Cloudflare doğrulaması isteyebilir. Bir listeye erişilemezse diğerlerinden okunabilen kayıtlar döner. Kaynak `403` verdiğinde ve hiç kayıt alınamadığında API `502` ile `detail.code: source_blocked` ve `detail.upstreamStatus: 403` döndürür.

## KAP şirket bildirimleri

`GET /news/kap` KAP'ın herkese açık Türkçe bildirim listesinden şirket duyurularını getirir. Serviste `API_KEY` ayarlanmışsa isteğe `X-API-Key` ekleyin.

```bash
curl 'http://127.0.0.1:8000/news/kap?limit=20'
curl 'http://127.0.0.1:8000/news/kap?symbol=CANTE&fromDate=2026-12-21&toDate=2026-12-23'
curl 'http://127.0.0.1:8000/news/kap?afterId=1715600&limit=100'
```

- `symbol` tek bir hisse koduyla tam eşleşir. Büyük ve küçük harf fark etmez.
- `fromDate` ve `toDate` Türkiye saatine göre iki uç dahil en fazla 7 takvim gününü kapsar. Varsayılan aralık bugün ve önceki iki gündür.
- `limit` varsayılan 50, en fazla 200 kayıttır. Varsayılan sıralama bildirim numarasına göre azalandır.
- `afterId` verilince daha büyük numaralar artan sırayla döner. Bir aralığı baştan almak için 0 ile başlayın. `hasMore` doğruysa aynı tarih ve sembol filtreleriyle son işlenen `disclosureIndex` değerini sonraki istekte gönderin. Tekrarları bu numarayla önleyin.
- `total` filtrelenmiş kayıt sayısı, `count` o yanıttaki kayıt sayısıdır. `items` içinde başlık, varsa özet, şirket, kodlar, bildirim sınıfı, yayın saati ve tam metin için KAP bağlantısı bulunur.

KAP web sitesinin kullandığı `/tr/api/disclosure/list/main` kaynağına `IGS` şirket filtresiyle istek yapılır. Fonlar, kodsuz kayıtlar ve `DUY` sınıfı hariç tutulur. Son sorgulanan tarih aralığı işlem başına 30 saniye önbellekte tutulur. Kaynak yanıtı okunamazsa 502, zaman aşımında 504 döner. KAP'ın web arayüzündeki değişiklikler entegrasyonu etkileyebilir.

### KAP bildirim detayı

`GET /news/kap/{disclosureIndex}` tek bir bildirimi getirir. `GET /news/kap` yanıtındaki `items[].disclosureIndex` değerini kullanın. Numara biliniyorsa önce listeyi çağırmanız gerekmez.

```bash
curl 'http://127.0.0.1:8000/news/kap/1716455'
```

Yanıt tek bir JSON nesnesidir. Listedeki bildirim alanlarına ek olarak:

- `content`: Bildirim sayfasındaki Türkçe metin.
- `attachments`: Ek dosyaların `name` ve `url` alanları. Ek yoksa `[]`.
- `attachment_content`: Ek varsa KAP'ın `/tr/api/notification/export/word/{disclosureIndex}` çıktısındaki düz metin, ardından dosya adlarıyla birlikte okunabilen PDF metinleri. Ek yoksa veya hiçbir metin alınamazsa `null`.

Word çıktısı, eklerin kendisini değil bildirim metnini içerir. Örneğin `1716455` numaralı bildirimdeki işlem tablosu ayrı PDF'den okunur. Servis ilk 5 PDF'nin ilk 50'şer sayfasını `pdftotext` ile işler; taranmış görsellere OCR uygulanmaz. Her indirme `MAX_HTML_BYTES` ile sınırlıdır. Metin çıktısı 1 MB'ı aşan PDF'ler atlanır. Ekler için toplam süre `EXTRACTION_TIMEOUT_SECONDS` ile sınırlıdır. Bir ek okunamazsa diğer metinler ve tüm ek bağlantıları yine döner.

Geçersiz bildirim numarası için `422`, KAP'ta bulunmayan bildirim için `404`, okunamayan sayfa için `502`, zaman aşımı için `504` döner. `API_KEY` tanımlıysa `X-API-Key` başlığı bu çağrı için de zorunludur.

## Hızlı başlangıç

Docker Engine ve Docker Compose eklentisi kurulu bir Linux sunucuda:

```bash
unzip news-extractor-api.zip
cd news-extractor-api
cp .env.example .env
docker compose up -d --build
```

İlk başlatmada bağımlılıklar indirilir ve image oluşturulur. Sonraki başlatmalarda Docker önbelleği kullanılır.

Durum ve loglar:

```bash
docker compose ps
docker compose logs --tail=100 -f
```

Yerel adresler:

- Sağlık kontrolü: <http://127.0.0.1:8000/health>
- Swagger arayüzü: <http://127.0.0.1:8000/docs>
- Haber çıkarımı: `POST http://127.0.0.1:8000/news/extract`
- Kurum dizini: `GET http://127.0.0.1:8000/kurumlar`
- Kurum haberleri: `GET http://127.0.0.1:8000/kurumlar/{slug}`
- Kulüp dizini: `GET http://127.0.0.1:8000/kulupler`
- Kulüp haberleri: `GET http://127.0.0.1:8000/kulupler/{slug}`
- Holding dizini: `GET http://127.0.0.1:8000/holdingler`
- Holding haberleri: `GET http://127.0.0.1:8000/holdingler/{slug}`
- Banka dizini ve haberleri: `GET /bankalar`, `GET /bankalar/{slug}`
- Tüm kampanya kaynakları: `GET /kampanya`
- Banka kampanyaları: `GET /kampanya/bankalar`, `GET /kampanya/bankalar/{slug}`
- Alışveriş kampanyaları: `GET /kampanya/alisveris`, `GET /kampanya/alisveris/a101`
- KAP bildirimleri: `GET http://127.0.0.1:8000/news/kap`
- KAP bildirim detayı: `GET http://127.0.0.1:8000/news/kap/{disclosureIndex}`

`/health`, API sürecinin yanıt verebildiğini gösterir. Belirli bir haber sitesine erişimi veya o sitenin başarılı çıkarılmasını test etmez.

### Başka bir bilgisayardan erişmek

Varsayılan `BIND_HOST=127.0.0.1` ayarı portu sunucunun yerel arayüzüne açar. Sunucudaki servise kendi bilgisayarındaki Postman üzerinden erişmek için SSH tüneli kullanabilirsin:

```bash
ssh -L 8000:127.0.0.1:8000 kullanici@SUNUCU_IP
```

Bu bağlantı açıkken Postman'da `http://127.0.0.1:8000` kullanılır. Doğrudan ağ erişimi istiyorsan `.env` içinde `BIND_HOST=0.0.0.0` ve boş olmayan bir `API_KEY` ayarla; portun erişimini sunucunun güvenlik duvarından sınırla. Uygulamayı ardından yeniden oluştur:

```bash
docker compose up -d --build
```

`API_KEY` tanımlandığında haber çıkarma isteklerinde `X-API-Key` başlığı gönderilir. İnternet üzerinden kalıcı kullanım için servisi HTTPS sağlayan mevcut Nginx/Caddy yapının arkasına koyabilirsin.

## API kullanımı

### Sağlık kontrolü

```bash
curl --fail-with-body http://127.0.0.1:8000/health
```

### Bir haberin metnini ve metadata bilgilerini al

Aşağıdaki URL bir yer tutucudur; gerçek haber adresiyle değiştir:

```bash
curl --fail-with-body --max-time 70 \
  -X POST http://127.0.0.1:8000/news/extract \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://example.com/article","language":"tr"}'
```

API anahtarı tanımladıysan aynı isteğe şu başlığı ekle:

```text
X-API-Key: KENDI_ANAHTARIN
```

İstek alanları:

| Alan | Tip | Açıklama |
|---|---|---|
| `url` | string | Çıkarılacak haberin HTTP/HTTPS adresi. |
| `language` | string veya null | İki küçük harfli dil kodu. Türkçe haber için `"tr"`; otomatik dil seçimi için `null`. Gönderilmezse `"tr"` kullanılır. |

Otomatik dil seçimi örneği:

```json
{
  "url": "https://example.com/article",
  "language": null
}
```

### Başarılı cevap

Aşağıdaki JSON **temsili bir yanıtın temel alanlarını** gösterir. Gerçek içerik ve tarih bir haber sayfasından alınmamıştır:

```json
{
  "success": true,
  "url": "https://example.com/article",
  "resolvedUrl": "https://example.com/article",
  "title": "Örnek haber başlığı",
  "description": "Haber sitesinin yayımladığı kısa açıklama.",
  "image": "https://example.com/images/article.jpg",
  "publishDate": "2026-10-26T10:30:00+03:00",
  "modifiedDate": null,
  "content": "Haberin temizlenmiş metni bu alanda, paragraflarıyla birlikte döner.",
  "authors": ["Örnek Yazar"],
  "publisher": "Örnek Haber",
  "language": "tr",
  "extractor": "newspaper4k",
  "fallbackUsed": false,
  "fallbackReason": null
}
```

Tam yanıttaki alanlar:

| Alan | Anlamı |
|---|---|
| `success` | Kabul edilebilir haber gövdesi çıkarıldığında `true`. |
| `url` | İstekte gönderilen adres. |
| `resolvedUrl` | HTTP yönlendirmelerinden sonra HTML'in alındığı adres. |
| `title` | Haber başlığı; bulunamazsa `null`. |
| `description` | Yayıncının metadata açıklaması; bulunamazsa `null`. AI özeti değildir. |
| `image` | Ana görselin URL'si; bulunamazsa `null`. Görsel dosyası indirilmez. |
| `publishDate` | Sayfada açıkça belirtilen yayın tarihi; bulunamazsa `null`. |
| `modifiedDate` | Sayfada belirtilen güncelleme tarihi; bulunamazsa `null`. |
| `content` | Çıkarılan haber gövdesinin düz metni. |
| `authors` | Bulunabilen yazar bilgileri. |
| `publisher` | Bulunabilen yayıncı/site adı. |
| `language` | Sonuçta kullanılabilen dil bilgisi. |
| `extractor` | Kabul edilen gövdeyi üreten motor: `newspaper4k`, `custom` veya `trafilatura`. |
| `fallbackUsed` | Gövdenin Newspaper4k sonrasındaki bir denemeden gelip gelmediği. |
| `fallbackReason` | İlk motorun neden yeterli görülmediği; fallback yoksa `null`. |
| `wordCount`, `charCount` | Döndürülen metnin kelime ve karakter sayıları. |
| `attempts` | Denenen motorlar ve çıkarım denemelerine ait tanılama bilgileri. |
| `warnings` | Sonucu değerlendirirken kullanılabilecek uyarılar. |
| `fieldSources` | Alanların hangi kaynaktan elde edildiğine ait bilgiler. |
| `publishDateSource` | Yayın tarihi alanının kaynağı. |
| `publishDatePrecision` | `date`, `datetime` veya tarih bulunamadığında `null`. |
| `fetchedAt` | HTML'in alındığı zaman. Yayın tarihi değildir. |
| `durationMs` | İsteğin işlem süresi, milisaniye. |

Bir haberin açıklaması veya görseli bulunamayabilir. Metadata'nın eksik olması tek başına haber metni çıkarımını başarısız yapmaz. İstemci tarafında bu alanları nullable tut.

### Tarih davranışı

Servis yayın tarihini yalnızca sayfada yayın tarihi olarak belirtilmiş kaynaklardan alır. Güncelleme tarihi `publishDate` yerine kullanılmaz; URL'deki tarih veya istek zamanı yayın tarihi olarak atanmaz.

Kaynak yalnızca `2026-10-26` veriyorsa tarih bu hassasiyette korunur. Saat veya saat dilimi bulunmadığında bunlar tahmin edilmez. Bu nedenle .NET örneğinde `publishDate` ve `modifiedDate` alanları `string?` olarak modellenmiştir. Veritabanında UTC'ye dönüştürmeden önce kaynağın saat dilimi bilgisini ve `publishDatePrecision` alanını dikkate al.

## Newspaper4k → siteye özel kurallar → Trafilatura

1. URL ve yönlendirmeler doğrulanır; sayfa HTML'i bir kez indirilir. Sanayi Bakanlığının boş yükleme ekranı ve yalnızca görsel içeren valilik duyuruları için aşağıda açıklanan ek istekler yapılabilir.
2. Newspaper4k, bu HTML'den haber gövdesini ve metadata bilgilerini çıkarır.
3. Gövdenin **hem** `MIN_TEXT_CHARS` **hem de** `MIN_WORD_COUNT` koşulunu karşılaması gerekir.
4. Newspaper4k hata verirse veya gövde reddedilirse eşleşen site kuralı (`custom`) denenir. Kısa valilik haberleri için aşağıda belirtilen istisna geçerlidir.
5. Kural yoksa veya başarısız olursa Trafilatura çalışır. Hiçbir motor kabul edilebilir gövde üretemezse HTTP `422` ve yapılandırılmış hata ayrıntısı döner. Başarılıymış gibi boş haber üretilmez.

### İçişleri Bakanlığı

`icisleri.gov.tr` ve `www.icisleri.gov.tr` için tek bir `.detail-content-container` içindeki `.page-title` ve `.icerik` kullanılır. Son paragraf “Kamuoyuna saygıyla duyurulur.” ise ve Newspaper4k bu cümleyi atladıysa `fallbackReason` değeri `missing_closing_paragraph` olur.

Yapılandırılmış yayın tarihi yoksa içerikle aynı üst öğedeki `.dateandtag .card-date` okunur. Örneğin `21.12.2026` için `publishDate` değeri `2026-12-21`, kaynak `custom.icisleri.card-date` olur. Yalnızca tarih tamamlanırsa `extractor` hâlâ `newspaper4k` ve `fallbackUsed` değeri `false` kalır.

### Adalet Bakanlığı

`adalet.gov.tr` ve `www.adalet.gov.tr` adreslerinde tek bir `.icalan` içindeki `.icmetinalan` haber gövdesidir. `basin.adalet.gov.tr` adresinde tekil `.icbaslik` ve `.icmetinalan` öğeleri yeterlidir. Yapılandırılmış başlık yoksa `.icbaslik` öğesinin doğrudan metni alınır. Böylece alt öğedeki tarih başlığa eklenmez.

Yapılandırılmış yayın tarihi yoksa `.icbaslik > div` içindeki `19.12.2026` veya başlığın içinde ya da kardeşi olan `span.date` içindeki `19 Aralık 2026, Cumartesi` değeri `2026-12-19` olarak döner. İki tarih çelişirse yayın tarihi boş kalır.

### Hazine ve Maliye Bakanlığı

`hmb.gov.tr` ve `www.hmb.gov.tr` duyurularında `h1#page-title` başlığı ve `div[itemprop="articleBody"]` gövdesi eşleştiğinde özel kural devreye girer. Yapılandırılmış yayın tarihi yoksa `div.haber-detay-meta` okunur. Örneğin `11 Aralık 2026` değeri `2026-12-11` olarak döner. Gövdedeki başvuru ve sınav tarihleri yayın tarihi olarak kullanılmaz.

### Millî Savunma, Sanayi ve Teknoloji, Tarım ve Orman bakanlıkları

| Alan adı (www ile veya www olmadan) | Başlık | Tarih | Haber metni |
|---|---|---|---|
| `msb.gov.tr` | `h1.haber-title` | `small.date` içindeki Tarih etiketi | `div.haber-content` |
| `sanayi.gov.tr` | `span.c-5a` | Tarih etiketi içeren `p.c-5a` | Diğer `p.c-5a` ve iç içe paragrafları |
| `tarimorman.gov.tr` | `h3.page-title[itemprop="name"]` | `span.itemDateCreated` | `div.itemBody` içindeki `ExternalClass` ile başlayan bölüm |

Bu üç şablonda Newspaper4k metni başlık veya sayısal tarih etiketiyle başlatırsa `header_in_content` gerekçesiyle özel kural denenir. Son dolu paragraf en az dört kelimeyse son sekiz kelimesi (daha kısaysa tamamı) çıktıda aranır. Bulunamazsa gerekçe `missing_closing_paragraph` olur.

Sanayi ve Teknoloji Bakanlığında yapılandırılmış görsel yoksa `img.news-img` öğesinin `src` değeri kullanılır. Değişken Angular öznitelikleri aranmaz. Haber sayfası yalnızca Angular yükleme ekranını döndürürse `/medya/haber/` ve `/medya/haber-detayi/` yollarındaki haber kimliğiyle bakanlığın `https://api.sanayi.gov.tr/api/haber/GetHaber` servisine tek bir ek istek yapılır. Bu istek yönlendirme izlemez ve ilk indirmeyle aynı süre ve boyut bütçesini paylaşır. Dönen `hid` haber kimliğiyle eşleşmelidir. Haber adresi `resolvedUrl` alanında korunur.

Tarım ve Orman Bakanlığında tarih sonundaki eğik çizgi temizlenir ve özel kural `.latest_posts` bölümlerini atlar.

### Ticaret Bakanlığı

`ticaret.gov.tr` ve `www.ticaret.gov.tr` sayfalarında tek bir `div.__content` gövdesi yeterlidir. Başlık eksikse tekil `h1` kullanılabilir. Newspaper4k tek hücreli tablolardaki bir ara başlığı veya “Kamuoyuna saygıyla duyurulur.” kapanışını atlarsa özel kural çalışır. `fallbackReason` değeri sırasıyla `missing_table_heading` veya `missing_closing_paragraph` olur.

Yapılandırılmış yayın tarihi yoksa gövdeyle aynı seviyedeki, kardeş `header` içindeki veya hemen önceki `div` içindeki doğrudan sınıfsız `span` öğeleri kontrol edilir. Birden fazla farklı tarih bulunursa tarih atanmaz. `21 Aralık 2026` değeri `2026-12-21` ve kaynak `custom.ticaret.span` olarak döner.

### Aile ve Sosyal Hizmetler Bakanlığı

`aile.gov.tr` ve `www.aile.gov.tr` üzerinde `/haberler/<haber-adı>/` sayfalarında yapılandırılmış yayın tarihi eksikse `span.date` okunur. Örneğin `19 Aralık 2026, Cumartesi` değeri `2026-12-19` olarak döner. Kaynak `custom.aile.span.date` olur. Farklı tarihler çelişirse bu alandan tarih alınmaz. Bu kural yalnızca tarihi tamamlar. Newspaper4k metni kabul edildiğinde `fallbackUsed` değeri `false` kalır.

### Çalışma ve Sosyal Güvenlik Bakanlığı

`csgb.gov.tr` ve `www.csgb.gov.tr` üzerindeki `/haberler/<haber-adı>/` sayfalarında yayın tarihi eksikse `section.news-item` içindeki `h2.page-title` başlığını izleyen `p.text-center` okunur. Aradaki HTML yorumları atlanır. Bu bölüm yoksa sayfada tek bir geçerli tarih veren `p.text-center` öğeleri değerlendirilir. `17 Aralık 2026, Perşembe` için sonuç `2026-12-17`, kaynak `custom.csgb.p.text-center` olur.

### Enerji ve Tabii Kaynaklar Bakanlığı

`enerji.gov.tr/haber-detay` ve `www.enerji.gov.tr/haber-detay` adreslerinde yapılandırılmış yayın tarihi eksikse `h1` başlığını içeren tekil `.page-wrapper` bölümünde `div > span.-f14.font-weight-bold.text-warning` okunur. Başlıkla tarih arasında özet ve görsel bulunabilir. Farklı tarihler çelişirse bu kural tarih üretmez.

### Gençlik ve Spor Bakanlığı

`gsb.gov.tr` ve `www.gsb.gov.tr` sayfalarında tekil `.news_detail` bölümündeki `.news_detail_top .news_detail_top_date` yayın tarihi için, `.news_detail_img > img` ana görsel için kullanılır. Yapılandırılmış açıklama boşsa `.news_detail_text` içindeki ilk dolu paragraf açıklamayı sağlar. Kaynağı `fieldSources.description` alanında `custom.gsb.news_detail_text.p` olarak görünür. Newspaper4k gövdeyi çıkaramazsa özel kural `h1.news_detail_title` ve `.news_detail_text` öğelerini kullanır. Galeri ve diğer haberler gövdeye katılmaz.

### Millî Eğitim Bakanlığı

`meb.gov.tr` ve `www.meb.gov.tr` için tüm metin çıkarıcılar yalnızca `.article-detay` bölümünü işler. `.content-image` içindeki `.date > p` alanından saatli yayın tarihi alınır ve görsel bölümü gövdeden çıkarılır. Böylece “Güncel Haberler” ve kartlardaki tarihler metne eklenmez. `/tr` ile biten adreslerde dil `tr` olarak döner. Kaynakta saat dilimi yoksa saat korunur ve `publish_date_timezone_missing` uyarısı verilir.

### Valilik haberleri

Ortak şablon 81 valilik için tanımlıdır. Adana, Adıyaman, Afyonkarahisar, Ağrı, Amasya, Ankara, Antalya, Artvin, Aydın, Balıkesir, Bilecik, Bingöl, Bitlis, Bolu, Burdur, Bursa, Çanakkale, Çankırı, Çorum, Denizli, Diyarbakır, Edirne, Elazığ, Erzincan, Erzurum, Eskişehir, Gaziantep, Giresun, Gümüşhane, Hakkâri, Hatay, Isparta, İstanbul, İzmir, Kahramanmaraş, Kars, Kastamonu, Kayseri, Kırklareli, Kırşehir, Kocaeli, Konya, Kütahya, Malatya, Manisa, Mardin, Mersin, Muğla, Muş, Nevşehir, Niğde, Ordu, Rize, Sakarya, Samsun, Siirt, Sinop, Sivas, Tekirdağ, Tokat, Trabzon, Tunceli, Şanlıurfa, Uşak, Van, Yozgat, Zonguldak, Aksaray, Bayburt, Karaman, Kırıkkale, Batman, Şırnak, Bartın, Ardahan, Iğdır, Kilis, Düzce, Karabük, Yalova ve Osmaniye alan adları www ile veya www olmadan eşleşir.

Yalnızca `.detail-content-container .icerik` içindeki haber metni işlenir. Tarih `.dateandtag .card-date` alanından alınır. İlk görselin `data-src` adresi varsa o, yoksa `src` kullanılır. Çerez politikası, galeri açıklamaları, tekrarlanan başlık, tüm haberlere dönüş bağlantıları ve gömülü sosyal medya paylaşımları ayıklanır. Gövdenin sonunda tek başına tekrarlanan yayın tarihi çıkarılır. Açıklama eksikse ilk dolu paragraf 50–500 karakter arasındayken açıklama olarak kullanılır. Newspaper4k metnin sonunu atladığında özel kural devreye girer.

Kısa ziyaret haberleri için yalnızca valilik şablonunda, başlık ve yayın tarihi mevcutsa `custom` motoru varsayılan 40 kelimelik sınır yerine 35 kelime arar. Haber gövdesinde ayrıca geçerli bir görsel adresi varsa ve her iki eşik de varsayılan değerindeyse `custom` motoru en az 140 karakter ve 18 kelime arar. Varsayılanlardan farklı ayarlanan eşikler korunur.

**Görsel olarak yayımlanan duyurular.** Metin çıkarıcılar başarısız olduğunda ve temizlenmiş valilik gövdesi boşsa, başlık, yayın tarihi ve tek bir görsel bulunması koşuluyla Türkçe Tesseract OCR denenir. Docker imajı Türkçe dil paketini içerir. Yalnızca aynı HTTPS kaynağının `/kurumlar/<alan-adı>/` dizinindeki JPEG ve PNG dosyaları indirilir. Yönlendirme izlenmez. Görsel boyutu en fazla 5 MB ve 8 milyon pikseldir. OCR sonuçları `extractor=custom`, `fieldSources.content=custom.ocr` ve `content_from_ocr` uyarısıyla işaretlenir. Özellikle özel adları ve sayıları kaynak görselde doğrulayın.

İstanbul Valiliği farklı bir ara sertifika gönderdiği için yalnızca `istanbul.gov.tr` ve `www.istanbul.gov.tr` HTTPS adreslerinde [GlobalSign GCC R46 OV TLS CA 2025](https://secure.globalsign.com/cacert/gsgccr46ovtlsca2025.crt) ara sertifikası `app/gsgccr46ovtlsca2025.pem` dosyasından yüklenir. Alan adı doğrulaması ve sistem köküne kadar zincir doğrulaması zorunludur. Ara sertifikanın SHA-256 değeri `D160E2DE4E56CB10B66C1CB0ADCB79CF93C78DCD9DB30C2018220262C04063F9` olarak doğrulandı. Sunucu doğru zinciri göndermeye başladığında bu ek dosya ve özel TLS ayarı kaldırılabilir.

### Ortak kamu haber başlıkları

Siteye özel şablon eşleşmediğinde `.gov.tr` sayfalarında tek bir haber başlığı (`h1`) aranır. Menü, yan panel ve alt bilgideki başlıklar sayılmaz. Aşağıdaki alanlar yalnızca eksik bilgileri tamamlar. Metin çıkarma sırası değişmez.

| Tarih alanı | Aranan konum | Örnek |
|---|---|---|
| `div.news_detail_top_date` | `h1` öğesinin hemen öncesi veya sonrası | 19 Aralık 2026 Cumartesi |
| `div.date > p` | `h1` öğesine bitişik tarih alanında `.bi-clock` simgesi bulunur | 21 Aralık 2026 11:31 |
| `p.text-center` | `h1` öğesinin hemen öncesi veya sonrası | 17 Aralık 2026, Perşembe |
| `.haber-detay-baslik-wrapper > .info > ul > li > span` | Aynı kapsayıcıda doğrudan `h1` bulunur. Eksik başlık da buradan alınır. | 19 Aralık 2026 |
| `span.-f14.font-weight-bold.text-warning` | `h1` öğesinin hemen öncesi veya sonrası | 19.12.2026 |

Geçerli tarihler birbiriyle çelişirse bu kurallardan yayın tarihi üretilmez.

### Yeni site ekleme

Aynı yapıyı kullanan yeni bir site için [app/site_rules.py](app/site_rules.py) dosyasındaki `RULES` sözlüğüne www öneki olmadan alan adını ve uygun `SiteRule` alt sınıfının örneğini ekleyin. Sınıf adlarını noktasız yazın. Kimlik veya öznitelik seçimi için HMB örneğindeki gibi `.//` ile başlayan XPath ifadeleri kullanabilirsiniz. Örnek HTML ile [tests/test_site_rules.py](tests/test_site_rules.py) içinde eşleşmeyi ve ilgisiz tarihlerin dışlandığını doğrulayın.

Varsayılan koşullar **en az 200 karakter ve en az 40 kelime**dir. Bunlar metnin eksiksizliğini kanıtlayan ölçüler değildir; boş veya açıkça yetersiz çıktıyı ayırmaya yarayan eşiklerdir. Kısa haberleri de topluyorsan eşikleri düşürebilirsin. Menü metni gibi ilgisiz içeriklerin kabul edilme ihtimalini hedef sitelerinden örneklerle değerlendir.

Sayfaya hiç erişilemezse çıkarım motorunu değiştirmek bu sorunu çözmez. Fallback, indirilebilmiş HTML üzerindeki metin çıkarımı için çalışır. Trafilatura da aynı kaynak HTML'i kullandığından JavaScript ile sonradan gelen veya kaynağa hiç eklenmeyen içeriği yaratamaz.

## Ayarlar

Değerler `.env` üzerinden belirlenir:

| Değişken | Varsayılan | Açıklama |
|---|---:|---|
| `BIND_HOST` | `127.0.0.1` | Docker portunun host üzerinde bağlanacağı arayüz. |
| `PORT` | `8000` | Host üzerinde kullanılacak API portu. |
| `API_KEY` | boş | İsteğe bağlı `X-API-Key` doğrulaması; dış erişimde tanımla. |
| `FETCH_TIMEOUT_SECONDS` | `20` | HTML indirme işlemi için süre sınırı. |
| `EXTRACTION_TIMEOUT_SECONDS` | `20` | İşçi bekleme/başlatma süresi ile tüm çıkarım denemelerini kapsayan bütün ayrıştırma işi için süre sınırı. Her motora ayrı 20 saniye verilmez. |
| `MAX_HTML_BYTES` | `5000000` | Açılmış HTML gövdesinin en fazla bayt boyutu. |
| `MAX_REDIRECTS` | `5` | İzlenebilecek HTTP yönlendirmesi sayısı. |
| `MAX_CONCURRENT_REQUESTS` | `4` | Eşzamanlı haber çıkarma isteklerinin sınırı. |
| `MAX_PARSER_WORKERS` | `2` | Eşzamanlı ayrıştırma işlerinin sınırı. |
| `MIN_TEXT_CHARS` | `200` | Kabul edilecek metnin en az karakter sayısı. |
| `MIN_WORD_COUNT` | `40` | En az kelime sayısı. Kısa valilik haberleri için yukarıdaki istisna geçerlidir. |
| `USER_AGENT` | `Brand724NewsExtractor/1.0` | Haber sitesine gönderilen istemci tanımı. |

Değişikliklerden sonra `docker compose up -d --build` çalıştır. İndirme veya ayrıştırma sürelerini artırırsan .NET/Postman ve varsa reverse proxy zaman aşımlarını da buna uygun ayarla. Örnek .NET istemcisi varsayılan ayarlar için 70 saniyelik istemci zaman aşımı kullanır.

## Hatalar ve sınırlar

- **HTTP 400:** URL veya hedef adres izin verilen koşulları karşılamıyor.
- **HTTP 401:** API anahtarı etkin; `X-API-Key` eksik veya yanlış.
- **HTTP 413:** HTML boyutu `MAX_HTML_BYTES` sınırını aşıyor.
- **HTTP 415:** Kaynak uygun bir HTML yanıtı veya desteklenen içerik kodlaması döndürmedi.
- **HTTP 422:** İstek doğrulaması başarısız veya hiçbir motor kabul edilebilir haber metni çıkaramadı. JSON içindeki `detail` alanını incele.
- **HTTP 502:** Kaynak siteye erişim, HTTP yanıtı veya yönlendirme işlemi başarısız oldu. Varsa `detail.upstreamStatus` kaynak sitenin HTTP durumunu gösterir.
- **HTTP 503:** Eşzamanlı istek sınırı dolu. İstemcide eşzamanlılığı azaltıp gecikmeli yeniden deneme kullan; `Retry-After` başlığını dikkate al.
- **HTTP 504:** İndirme veya ayrıştırma için ayrılan süre aşıldı. Ayrıştırma zaman aşımında çalışan ayrıştırma işi sonlandırılır.
- **HTTP 500:** Beklenmeyen servis hatası. Container logunu incele. Örnek .NET istemcisi yapılandırılmış hata gövdesini korur.

Servis yalnızca genel internete ait HTTP/HTTPS hedeflerine, 80/443 portlarından erişir. Özel ağ, loopback ve yerel hedefler engellenir; yönlendirmeler de denetlenir. Örneğin haber URL'si olarak `http://localhost/...` veya intranet adresi gönderilemez. Bu kural API'nin kendi erişim adresinden bağımsızdır: istemci API'yi `localhost:8000` üzerinden çağırabilir.

Bu sürümde proxy ayarı, tarayıcı/JavaScript render etme veya oturum açma akışı bulunmaz. Bot doğrulaması, abonelik ekranı ve JavaScript ile yüklenen içerik hedef sayfanın HTML'ine erişimle ilgili ayrı durumlardır. Uzun bir sonuç dönmesi de haberin tüm paragraflarının kesinlikle alındığını göstermez. En çok izleyeceğin haber sitelerinden örnekleri ilk kullanımda kontrol et.

## Postman

`examples/NewsExtractor.postman_collection.json` dosyasını içe aktar. Koleksiyon değişkenleri:

| Değişken | Değer |
|---|---|
| `baseUrl` | `http://127.0.0.1:8000` veya servisin erişim adresi |
| `apiKey` | `.env` içindeki API anahtarı; anahtar kullanılmıyorsa boş |
| `newsUrl` | Gerçek bir haber URL'si; varsayılan adres yalnızca yer tutucudur |

Önce **Health**, ardından **Extract — Turkish** isteğini çalıştır. Otomatik dil için **Extract — Auto language** isteğini kullan. Fallback istekle zorlanmaz; Newspaper4k sonucuna göre otomatik seçilir.

## .NET 8 örneği

`examples/Brand724Client.cs` dosyası, konsol kullanım örneği ve yeniden kullanılabilir `Brand724NewsClient` sınıfını içerir. İstemci, uygulama boyunca tekrar kullanılacak bir `HttpClient` alır; kendi içinde her istekte yeni `HttpClient` oluşturmaz.

Hızlı deneme:

```bash
dotnet new console -n Brand724NewsDemo -f net8.0
cp examples/Brand724Client.cs Brand724NewsDemo/Program.cs
dotnet run --project Brand724NewsDemo -- 'https://example.com/article'
```

Gerçek haber adresini kullan. API adresini ve anahtarını kod yerine ortam değişkenleriyle belirleyebilirsin:

```bash
export NEWS_EXTRACTOR_BASE_URL='http://127.0.0.1:8000/'
export NEWS_EXTRACTOR_API_KEY='KENDI_ANAHTARIN'
dotnet run --project Brand724NewsDemo -- 'https://example.com/article'
```

Üretim uygulamanda istemci sınıfını ayrı dosyaya taşıyıp DI ile yönetilen `HttpClient` üzerinden kullanabilirsin. API'den dönen haber metni `Content` alanındadır. Hata halinde `NewsExtractionApiException` HTTP durum kodunu, varsa hata kodunu ve ham JSON cevabını taşır. API anahtarını uygulama loglarına yazdırma.

## Yerel testler

Python sanal ortamında:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Docker test aşaması:

```bash
docker build --target test -t news-extractor-api:test .
```

Otomatik testler hata/fallback davranışını ve servis sınırlarını doğrulamak içindir. Canlı sitelerdeki erişim koşulları ve HTML değişiklikleri ayrıca gerçek URL'lerle değerlendirilmelidir.

`examples/synthetic-success.json` ve `examples/synthetic-fallback.json`, paketteki özgün Türkçe test HTML'inden üretilmiş örnek sonuçlardır. Fallback örneğinde ilk motorun boş sonuç vermesi test amacıyla simüle edilmiştir; ikinci motor gerçek Trafilatura'dır. `VALIDATION.md`, bu paketin hazırlanırken tamamlanan kontrollerini ve ortam nedeniyle tamamlanamayan kontrollerini açıklar.

### Bağımlılık sürümleri

Runtime ve test bağımlılıklarının tamamı sürüm ve paket hash değerleriyle kilitlenmiştir. `requirements.in` doğrudan bağımlılıkları, `requirements.txt` tam runtime kilidini içerir. Güncelleme gerektiğinde `uv` kurulu geliştirme ortamında `sh scripts/lock-dependencies.sh` çalıştırıp testleri yeniden uygula. Dockerfile resmî Python imajını digest değeriyle sabitler.

## Durdurma ve güncelleme

```bash
docker compose stop
```

Container ve Compose ağını kaldırmak için:

```bash
docker compose down
```

Kod veya bağımlılıklar güncellendiğinde:

```bash
docker compose up -d --build
```

## Kullanılan projeler ve belgeler

- [Newspaper4k kaynak kodu](https://github.com/AndyTheFactory/newspaper4k)
- [Newspaper4k API referansı](https://newspaper4k.readthedocs.io/en/latest/user_guide/api_reference.html)
- [Trafilatura kaynak kodu](https://github.com/adbar/trafilatura)
- [Trafilatura çıkarım API'si](https://trafilatura.readthedocs.io/en/latest/corefunctions.html)
- [Trafilatura: JavaScript ve çıkarım sorunları](https://trafilatura.readthedocs.io/en/latest/troubleshooting.html)
- [FastAPI: Docker ile çalıştırma](https://fastapi.tiangolo.com/deployment/docker/)

Bu paket, bu projeleri bir HTTP servisi içinde birleştirir. Yukarıdaki projelerin resmî Docker REST ürünü değildir.
