using System.Net.Mail;

var builder = WebApplication.CreateBuilder(args);
var key = builder.Configuration["API_KEY"];
if (string.IsNullOrWhiteSpace(key) || key.Length < 16)
    throw new InvalidOperationException("Set API_KEY to at least 16 characters.");
var app = builder.Build();
var gate = new object();
var leads = new Dictionary<Guid, Lead>();
var statuses = new HashSet<string> { "new", "contacted", "qualified", "closed" };

app.Use(async (context, next) =>
{
    if (context.Request.Path.StartsWithSegments("/api") &&
        context.Request.Headers["X-API-Key"] != key)
    {
        context.Response.StatusCode = 401;
        await context.Response.WriteAsJsonAsync(new { error = "Invalid API key." });
        return;
    }
    await next(context);
});

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
app.MapPost("/api/leads", (CreateLead input) =>
{
    var name = input.Name?.Trim();
    var email = input.Email?.Trim().ToLowerInvariant();
    if (string.IsNullOrEmpty(name) || name.Length > 120 ||
        string.IsNullOrEmpty(email) || email.Length > 254 ||
        !MailAddress.TryCreate(email, out var address) || address.Address != email)
        return Results.BadRequest(new { error = "Provide a name (1–120 chars) and a valid email (max 254 chars)." });
    lock (gate)
    {
        if (leads.Values.Any(x => x.Email == email))
            return Results.Conflict(new { error = "A lead with this email already exists." });
        var lead = new Lead(Guid.NewGuid(), name, email, "new", DateTimeOffset.UtcNow);
        leads.Add(lead.Id, lead);
        return Results.Created($"/api/leads/{lead.Id}", lead);
    }
});
app.MapGet("/api/leads", (string? status, int? page, int? pageSize) =>
{
    var p = page ?? 1;
    var size = pageSize ?? 20;
    if (p < 1 || p > 1000000 || size < 1 || size > 100 ||
        (status != null && !statuses.Contains(status)))
        return Results.BadRequest(new { error = "Invalid status or pagination. page: 1–1000000; pageSize: 1–100." });
    lock (gate)
    {
        var filtered = leads.Values.Where(x => status == null || x.Status == status)
            .OrderBy(x => x.CreatedAt).ThenBy(x => x.Id).ToArray();
        return Results.Ok(new { items = filtered.Skip((p - 1) * size).Take(size), total = filtered.Length, page = p, pageSize = size });
    }
});
app.MapGet("/api/leads/{id:guid}", (Guid id) =>
{
    lock (gate) return leads.TryGetValue(id, out var lead) ? Results.Ok(lead) : Results.NotFound();
});
app.MapPatch("/api/leads/{id:guid}/status", (Guid id, UpdateStatus input) =>
{
    if (input.Status == null || !statuses.Contains(input.Status))
        return Results.BadRequest(new { error = "Allowed statuses: new, contacted, qualified, closed." });
    lock (gate)
    {
        if (!leads.TryGetValue(id, out var lead)) return Results.NotFound();
        var updated = lead with { Status = input.Status };
        leads[id] = updated;
        return Results.Ok(updated);
    }
});
app.Run();

record CreateLead(string? Name, string? Email);
record UpdateStatus(string? Status);
record Lead(Guid Id, string Name, string Email, string Status, DateTimeOffset CreatedAt);
