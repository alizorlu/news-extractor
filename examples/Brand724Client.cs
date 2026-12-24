// .NET 8: Program.cs yerine bu dosyayı kopyalayarak çalıştırabilirsiniz.
// dotnet run -- "https://gercek-haber-adresi.example/haber"
// NEWS_EXTRACTOR_BASE_URL ve NEWS_EXTRACTOR_API_KEY ortam değişkenleri isteğe bağlıdır.

using System.Net;
using System.Net.Http.Json;
using System.Text.Json;

if (args.Length == 0)
{
    Console.Error.WriteLine("Kullanım: dotnet run -- <haber-url> [dil]");
    Console.Error.WriteLine("Dil için tr veya otomatik seçim amacıyla auto kullanın.");
    Environment.ExitCode = 2;
    return;
}

var baseUrl = Environment.GetEnvironmentVariable("NEWS_EXTRACTOR_BASE_URL")
    ?? "http://127.0.0.1:8000/";
var apiKey = Environment.GetEnvironmentVariable("NEWS_EXTRACTOR_API_KEY");
string? language = args.Length > 1 ? args[1] : "tr";
if (string.Equals(language, "auto", StringComparison.OrdinalIgnoreCase))
{
    language = null;
}

// Konsol örneğinde tek istemci oluşturulur. ASP.NET Core'da aynı sınıfı
// IHttpClientFactory / AddHttpClient<Brand724NewsClient> ile kullanabilirsiniz.
using var httpClient = new HttpClient
{
    BaseAddress = new Uri(baseUrl.TrimEnd('/') + "/"),
    Timeout = TimeSpan.FromSeconds(70)
};
if (!string.IsNullOrWhiteSpace(apiKey))
{
    httpClient.DefaultRequestHeaders.Add("X-API-Key", apiKey);
}

using var shutdown = new CancellationTokenSource();
Console.CancelKeyPress += (_, eventArgs) =>
{
    eventArgs.Cancel = true;
    shutdown.Cancel();
};

var client = new Brand724NewsClient(httpClient);
try
{
    var article = await client.ExtractAsync(args[0], language, shutdown.Token);
    Console.WriteLine($"Başlık: {article.Title}");
    Console.WriteLine($"Yayın tarihi: {article.PublishDate ?? "bulunamadı"}");
    Console.WriteLine($"Motor: {article.Extractor}; fallback: {article.FallbackUsed}");
    Console.WriteLine($"Kelime: {article.WordCount}; karakter: {article.CharCount}");
    Console.WriteLine(article.Content);
}
catch (NewsExtractionApiException exception)
{
    Console.Error.WriteLine($"API hatası {(int)exception.StatusCode}: {exception.Message}");
    if (exception.Details is { } details)
    {
        Console.Error.WriteLine(details.GetRawText());
    }
    Environment.ExitCode = 1;
}
catch (OperationCanceledException) when (shutdown.IsCancellationRequested)
{
    Console.Error.WriteLine("İstek kullanıcı tarafından iptal edildi.");
    Environment.ExitCode = 130;
}
catch (OperationCanceledException)
{
    Console.Error.WriteLine("HTTP istemcisinin zaman aşımı süresi doldu.");
    Environment.ExitCode = 1;
}
catch (HttpRequestException exception)
{
    Console.Error.WriteLine($"API bağlantı hatası: {exception.Message}");
    Environment.ExitCode = 1;
}
catch (JsonException exception)
{
    Console.Error.WriteLine($"API yanıtı beklenen JSON biçiminde değil: {exception.Message}");
    Environment.ExitCode = 1;
}

public sealed class Brand724NewsClient
{
    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);
    private readonly HttpClient _httpClient;

    public Brand724NewsClient(HttpClient httpClient)
    {
        _httpClient = httpClient;
    }

    public async Task<NewsExtractionResponse> ExtractAsync(
        string url,
        string? language = "tr",
        CancellationToken cancellationToken = default)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(url);

        using var response = await _httpClient.PostAsJsonAsync(
            "news/extract",
            new NewsExtractionRequest(url, language),
            JsonOptions,
            cancellationToken);

        var body = await response.Content.ReadAsStringAsync(cancellationToken);
        if (!response.IsSuccessStatusCode)
        {
            throw NewsExtractionApiException.FromResponse(response.StatusCode, body);
        }

        return JsonSerializer.Deserialize<NewsExtractionResponse>(body, JsonOptions)
            ?? throw new JsonException("API başarılı durum koduyla boş JSON yanıtı döndürdü.");
    }
}

public sealed record NewsExtractionRequest(string Url, string? Language);

public sealed record NewsExtractionResponse
{
    public bool Success { get; init; }
    public string Url { get; init; } = "";
    public string ResolvedUrl { get; init; } = "";
    public string? Title { get; init; }
    public string? Description { get; init; }
    public string? Image { get; init; }

    // Tarih yalnızca gün içerebilir veya saat dilimi içermeyebilir.
    // Tarih hassasiyetini korumak için otomatik DateTime dönüşümü yapılmaz.
    public string? PublishDate { get; init; }
    public string? ModifiedDate { get; init; }

    public string Content { get; init; } = "";
    public string[] Authors { get; init; } = [];
    public string? Publisher { get; init; }
    public string? Language { get; init; }
    public string Extractor { get; init; } = "";
    public bool FallbackUsed { get; init; }
    public string? FallbackReason { get; init; }
    public int WordCount { get; init; }
    public int CharCount { get; init; }

    // Tanılama alanları servis şemasına bağımlı bir iç model dayatılmadan korunur.
    public JsonElement? Attempts { get; init; }
    public JsonElement? Warnings { get; init; }
    public JsonElement? FieldSources { get; init; }
    public string? PublishDateSource { get; init; }
    public string? PublishDatePrecision { get; init; }
    public DateTimeOffset FetchedAt { get; init; }
    public double DurationMs { get; init; }
}

public sealed class NewsExtractionApiException : Exception
{
    public HttpStatusCode StatusCode { get; }
    public string? ErrorCode { get; }
    public JsonElement? Details { get; }
    public string ResponseBody { get; }

    private NewsExtractionApiException(
        HttpStatusCode statusCode,
        string message,
        string? errorCode,
        JsonElement? details,
        string responseBody) : base(message)
    {
        StatusCode = statusCode;
        ErrorCode = errorCode;
        Details = details;
        ResponseBody = responseBody;
    }

    public static NewsExtractionApiException FromResponse(HttpStatusCode statusCode, string body)
    {
        string? errorCode = null;
        var message = $"Haber çıkarımı HTTP {(int)statusCode} ile başarısız oldu.";
        JsonElement? details = null;

        try
        {
            using var document = JsonDocument.Parse(body);
            var root = document.RootElement;
            var detail = root.ValueKind == JsonValueKind.Object
                && root.TryGetProperty("detail", out var value)
                    ? value
                    : root;
            details = detail.Clone();

            if (detail.ValueKind == JsonValueKind.String)
            {
                message = detail.GetString() ?? message;
            }
            else if (detail.ValueKind == JsonValueKind.Object)
            {
                if (detail.TryGetProperty("message", out var messageValue)
                    && messageValue.ValueKind == JsonValueKind.String)
                {
                    message = messageValue.GetString() ?? message;
                }
                if (detail.TryGetProperty("code", out var codeValue)
                    && codeValue.ValueKind == JsonValueKind.String)
                {
                    errorCode = codeValue.GetString();
                }
            }
        }
        catch (JsonException)
        {
            // Reverse proxy vb. JSON dışı yanıt verirse HTTP kodu ve ham cevap korunur.
        }

        return new NewsExtractionApiException(statusCode, message, errorCode, details, body);
    }
}
