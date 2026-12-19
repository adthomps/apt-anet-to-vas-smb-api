using TeaShop.Services;
var builder = WebApplication.CreateBuilder(args);
builder.Services.AddControllersWithViews();
builder.Services.AddSingleton<AnetGateway>();
var app = builder.Build();
app.MapControllers();
app.Run();
