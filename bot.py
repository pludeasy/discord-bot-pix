import os
import discord
from discord.ext import commands
from flask import Flask, request, jsonify
import threading
import requests
import base64

# Tokens e configs
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
MERCADOPAGO_TOKEN = os.getenv("MERCADOPAGO_TOKEN")
PORT = int(os.getenv("PORT", 10000))

# Config do cargo VIP (ajuste com os IDs reais do seu servidor)
GUILD_ID = int(os.getenv("GUILD_ID", 0))       # ID do servidor
VIP_ROLE_ID = int(os.getenv("VIP_ROLE_ID", 0)) # ID do cargo VIP
DEFAULT_USER_ID = int(os.getenv("DEFAULT_USER_ID", 0))  # opcional

# Configuração do bot Discord
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True
bot = commands.Bot(command_prefix="/", intents=intents)

# Flask para Webhooks
app = Flask(__name__)

# Guardar temporariamente pedidos
pedidos = {}  # { payment_id: discord_user_id }

# Comando de compra VIP
@bot.command()
async def comprar(ctx):
    """
    Compra do VIP por R$20,00 fixo
    """
    valor = 20.00
    produto = "VIP"

    url = "https://api.mercadopago.com/v1/payments"
    headers = {
        "Authorization": f"Bearer {MERCADOPAGO_TOKEN}",
        "Content-Type": "application/json"
    }
    data = {
        "transaction_amount": valor,
        "description": produto,
        "payment_method_id": "pix",
        "payer": {
            "email": f"{ctx.author.id}@fake.com",  # associamos ID do user
            "first_name": str(ctx.author)
        }
    }

    response = requests.post(url, headers=headers, json=data)
    pagamento = response.json()

    if "id" in pagamento:
        payment_id = pagamento["id"]
        pedidos[payment_id] = ctx.author.id

        qr_code_copy = pagamento["point_of_interaction"]["transaction_data"]["qr_code"]
        qr_code_base64 = pagamento["point_of_interaction"]["transaction_data"]["qr_code_base64"]

        await ctx.send(f"✅ Pedido gerado para **{produto}** no valor de R$ {valor:.2f}!\n\n"
                       f"Copie o código PIX abaixo:\n```{qr_code_copy}```")

        # Salvar QR Code como imagem
        qr_bytes = base64.b64decode(qr_code_base64)
        with open("qrcode.png", "wb") as f:
            f.write(qr_bytes)
        await ctx.send(file=discord.File("qrcode.png"))

    else:
        await ctx.send("⚠️ Erro ao gerar pagamento no Mercado Pago.")

# Webhook do Mercado Pago
@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.json
    print("📩 Webhook recebido:", data)

    if data.get("type") == "payment":
        payment_id = data["data"]["id"]

        # Consultar status do pagamento
        url = f"https://api.mercadopago.com/v1/payments/{payment_id}"
        headers = {"Authorization": f"Bearer {MERCADOPAGO_TOKEN}"}
        r = requests.get(url, headers=headers).json()

        if r.get("status") == "approved":
            print("✅ Pagamento aprovado:", r)

            # Pega usuário do Discord associado
            discord_user_id = pedidos.get(payment_id, DEFAULT_USER_ID)

            if discord_user_id and GUILD_ID and VIP_ROLE_ID:
                guild = bot.get_guild(GUILD_ID)
                if guild:
                    member = guild.get_member(discord_user_id)
                    if member:
                        role = guild.get_role(VIP_ROLE_ID)
                        if role:
                            import asyncio
                            asyncio.run_coroutine_threadsafe(
                                member.add_roles(role),
                                bot.loop
                            )
                            print(f"🎉 Cargo VIP concedido a {member.display_name}!")
    return jsonify({"status": "ok"}), 200

# Thread Flask
def run_flask():
    app.run(host="0.0.0.0", port=PORT)

threading.Thread(target=run_flask).start()

# Rodar bot
bot.run(DISCORD_TOKEN)
