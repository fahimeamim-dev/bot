import discord
from discord.ext import commands, tasks
from discord import ButtonStyle, SelectOption
from discord.ui import Button, View, Select
import feedparser
import asyncio
import aiohttp
from aiohttp import web
import json
import random
import os
from datetime import datetime

# ============ CONFIG =============
TOKEN = "MTQxMzQ1OTM5NDQxODU3NzQ1MA.Gt66WE.DoI-QeOJjVIb-d6zj0NugPcrxlfwekvQ9lT-As"  # Your Bot Token

# Channel IDs for random posting
POST_CHANNEL_IDS = []

# YouTube RSS feeds to watch
YOUTUBE_RSS = [
    "https://www.youtube.com/feeds/videos.xml?channel_id=UCREtm7bpw9j8yR0b47zMUTA"
]

# Generic RSS/Atom feeds
RSS_FEEDS = [
    # Add your RSS feed URLs here
]

# Check intervals (seconds)
YOUTUBE_CHECK_INTERVAL = 300  # 5 minutes
RSS_CHECK_INTERVAL = 300

# Path to store last seen ids
STATE_FILE = "last_seen.json"

# Webhook endpoint path
WEBHOOK_PATH = "/incoming"

# Bot configuration
intents = discord.Intents.default()
intents.message_content = True  # For command handling
intents.guilds = True          # For server management
intents.members = True         # For member management
bot = commands.Bot(command_prefix="/", intents=intents)

# State management
def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"youtube": {}, "rss": {}}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

state = load_state()

# Helper functions
def pick_random_channel():
    if not POST_CHANNEL_IDS:
        return None
    chan_id = random.choice(POST_CHANNEL_IDS)
    return bot.get_channel(chan_id)

async def send_to_random_channel(title, url=None, description=None, thumbnail=None, source=None):
    channel = pick_random_channel()
    if channel is None:
        print("No channels configured in POST_CHANNEL_IDS.")
        return

    embed = discord.Embed(
        title=title or "New update",
        url=url or discord.Embed.Empty,
        description=description or discord.Embed.Empty,
        timestamp=datetime.utcnow()
    )
    if source:
        embed.set_footer(text=f"Source: {source}")
    if thumbnail:
        embed.set_thumbnail(url=thumbnail)
    try:
        await channel.send(embed=embed)
        print(f"Posted to #{channel.name} ({channel.id})")
    except Exception as e:
        print("Failed to send:", e)

# RSS Checkers
@tasks.loop(seconds=YOUTUBE_CHECK_INTERVAL)
async def check_youtube():
    for rss in YOUTUBE_RSS:
        try:
            feed = feedparser.parse(rss)
            if not feed.entries:
                continue
            latest = feed.entries[0]
            vid_id = latest.get("id") or latest.get("link")
            last = state.get("youtube", {}).get(rss)
            if vid_id != last:
                title = latest.get("title")
                link = latest.get("link")
                thumbnail = None
                media = latest.get("media_thumbnail") or latest.get("media$thumbnail")
                if media:
                    if isinstance(media, list):
                        thumbnail = media[0].get("url")
                    elif isinstance(media, dict):
                        thumbnail = media.get("url")
                await send_to_random_channel(title=title, url=link, thumbnail=thumbnail, source="YouTube")
                state.setdefault("youtube", {})[rss] = vid_id
                save_state(state)
        except Exception as e:
            print("YouTube check error:", e)

@tasks.loop(seconds=RSS_CHECK_INTERVAL)
async def check_rss():
    for rss in RSS_FEEDS:
        try:
            feed = feedparser.parse(rss)
            if not feed.entries:
                continue
            latest = feed.entries[0]
            entry_id = latest.get("id") or latest.get("link") or latest.get("title")
            last = state.get("rss", {}).get(rss)
            if entry_id != last:
                title = latest.get("title", "New post")
                link = latest.get("link")
                summary = latest.get("summary") or latest.get("description")
                thumbnail = None
                media = latest.get("media_thumbnail") or latest.get("media$thumbnail")
                if media:
                    if isinstance(media, list):
                        thumbnail = media[0].get("url")
                    elif isinstance(media, dict):
                        thumbnail = media.get("url")
                await send_to_random_channel(title=title, url=link, description=summary, thumbnail=thumbnail, source=rss)
                state.setdefault("rss", {})[rss] = entry_id
                save_state(state)
        except Exception as e:
            print("RSS check error:", e)

# Webhook handler
async def handle_incoming(request):
    try:
        data = await request.json()
    except:
        data = await request.post()
    src = data.get("source") or data.get("platform") or "webhook"
    title = data.get("title") or data.get("message") or data.get("text") or "New update"
    link = data.get("link")
    image = data.get("image") or data.get("thumbnail")
    asyncio.create_task(send_to_random_channel(title=title, url=link, thumbnail=image, source=src))
    return web.json_response({"status": "ok"})

# Webserver startup
async def start_webserver():
    app = web.Application()
    app.router.add_post(WEBHOOK_PATH, handle_incoming)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    print(f"Webhook server started at http://0.0.0.0:8080{WEBHOOK_PATH}")

class RSSModal(discord.ui.Modal):
    def __init__(self, rss_type="youtube"):
        super().__init__(title="Add RSS Feed")
        self.rss_type = rss_type
        if rss_type == "youtube":
            self.url = discord.ui.TextInput(
                label="YouTube Channel ID",
                placeholder="Enter the YouTube channel ID",
                required=True
            )
        else:
            self.url = discord.ui.TextInput(
                label="RSS Feed URL",
                placeholder="Enter the RSS feed URL",
                required=True
            )
        self.add_item(self.url)

    async def on_submit(self, interaction: discord.Interaction):
        if self.rss_type == "youtube":
            rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id=UCREtm7bpw9j8yR0b47zMUTA"
            if rss_url in YOUTUBE_RSS:
                await interaction.response.send_message("⚠️ This YouTube channel is already being monitored.", ephemeral=True)
                return
            YOUTUBE_RSS.append(rss_url)
            await interaction.response.send_message(f"✅ Added YouTube channel to monitoring list.", ephemeral=True)
        else:
            if self.url.value in RSS_FEEDS:
                await interaction.response.send_message("⚠️ This RSS feed is already being monitored.", ephemeral=True)
                return
            RSS_FEEDS.append(self.url.value)
            await interaction.response.send_message(f"✅ Added RSS feed to monitoring list.", ephemeral=True)

class ChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, action="add"):
        self.action = action
        super().__init__(
            placeholder="Select a channel...",
            channel_types=[discord.ChannelType.text]
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)
            return

        channel = self.values[0]
        if self.action == "add":
            if channel.id in POST_CHANNEL_IDS:
                await interaction.response.send_message(f"⚠️ #{channel.name} is already in the posting pool.", ephemeral=True)
                return
            POST_CHANNEL_IDS.append(channel.id)
            await interaction.response.send_message(f"✅ Added #{channel.name} to posting pool.", ephemeral=True)
        else:  # remove
            if channel.id not in POST_CHANNEL_IDS:
                await interaction.response.send_message(f"⚠️ #{channel.name} is not in the posting pool.", ephemeral=True)
                return
            POST_CHANNEL_IDS.remove(channel.id)
            await interaction.response.send_message(f"✅ Removed #{channel.name} from posting pool.", ephemeral=True)

class AdminPanel(View):
    def __init__(self):
        super().__init__(timeout=None)
        
    @discord.ui.button(label="🔄 Restart Server", style=ButtonStyle.danger, custom_id="restart_server", row=0)
    async def restart_server_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            await interaction.response.defer()
            guild = interaction.guild
            
            for channel in guild.channels:
                try:
                    await channel.delete()
                except:
                    pass
                    
            await guild.create_text_channel("general")
            await guild.create_text_channel("announcements")
            await guild.create_voice_channel("Voice Lobby")
            
            await interaction.followup.send("✅ Server cleaned & fresh channels created!")
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="🎮 Setup Tournament", style=ButtonStyle.primary, custom_id="setup_tournament")
    async def setup_tournament_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            await interaction.response.defer()
            await self.setup_tournament_ui(interaction)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)
            
    @discord.ui.button(label="🗑️ Clear Messages", style=ButtonStyle.secondary, custom_id="clear_messages")
    async def clear_messages_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            options = [
                SelectOption(label="100 messages", value="100"),
                SelectOption(label="500 messages", value="500"),
                SelectOption(label="1000 messages", value="1000"),
                SelectOption(label="Custom amount", value="custom")
            ]
            
            select = Select(placeholder="Select number of messages to clear...", options=options)
            
            async def select_callback(interaction: discord.Interaction):
                if select.values[0] == "custom":
                    await interaction.response.send_message("Please use the command: !clear_chat <number>", ephemeral=True)
                else:
                    limit = int(select.values[0])
                    await interaction.response.defer()
                    for channel in interaction.guild.text_channels:
                        try:
                            deleted = await channel.purge(limit=limit)
                            print(f"✅ Deleted {len(deleted)} messages in #{channel.name}")
                        except Exception as e:
                            print(f"⚠️ Cannot delete messages in #{channel.name}: {e}")
                    await interaction.followup.send(f"✅ Cleared last {limit} messages from all text channels.")
            
            select.callback = select_callback
            view = View()
            view.add_item(select)
            await interaction.response.send_message("Select number of messages to clear:", view=view, ephemeral=True)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="📺 Add YouTube Feed", style=ButtonStyle.success, custom_id="add_youtube", row=1)
    async def add_youtube_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            modal = RSSModal(rss_type="youtube")
            await interaction.response.send_modal(modal)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="📰 Add RSS Feed", style=ButtonStyle.success, custom_id="add_rss", row=1)
    async def add_rss_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            modal = RSSModal(rss_type="rss")
            await interaction.response.send_modal(modal)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="📋 List Feeds", style=ButtonStyle.secondary, custom_id="list_feeds", row=1)
    async def list_feeds_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            embed = discord.Embed(title="📋 Monitored Feeds", color=discord.Color.blue())
            
            if YOUTUBE_RSS:
                youtube_list = []
                for url in YOUTUBE_RSS:
                    channel_id = url.split("=")[-1]
                    youtube_list.append(f"• Channel ID: {channel_id}")
                embed.add_field(name="YouTube Channels", value="\n".join(youtube_list) or "None", inline=False)
            
            if RSS_FEEDS:
                rss_list = []
                for url in RSS_FEEDS:
                    rss_list.append(f"• {url}")
                embed.add_field(name="RSS Feeds", value="\n".join(rss_list) or "None", inline=False)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="➕ Add Channel", style=ButtonStyle.primary, custom_id="add_channel", row=2)
    async def add_channel_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            view = View()
            view.add_item(ChannelSelect(action="add"))
            await interaction.response.send_message("Select a channel to add to the posting pool:", view=view, ephemeral=True)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="➖ Remove Channel", style=ButtonStyle.secondary, custom_id="remove_channel", row=2)
    async def remove_channel_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            view = View()
            view.add_item(ChannelSelect(action="remove"))
            await interaction.response.send_message("Select a channel to remove from the posting pool:", view=view, ephemeral=True)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    @discord.ui.button(label="📋 List Channels", style=ButtonStyle.secondary, custom_id="list_channels", row=2)
    async def list_channels_button(self, interaction: discord.Interaction, button: Button):
        if interaction.user.guild_permissions.administrator:
            if not POST_CHANNEL_IDS:
                await interaction.response.send_message("No channels in the posting pool.", ephemeral=True)
                return
            
            channels = []
            for chan_id in POST_CHANNEL_IDS:
                channel = interaction.guild.get_channel(chan_id)
                if channel:
                    channels.append(f"• #{channel.name}")
            
            embed = discord.Embed(
                title="📋 Posting Pool Channels",
                description="\n".join(channels),
                color=discord.Color.blue()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message("❌ You need administrator permissions!", ephemeral=True)

    async def setup_tournament_ui(self, interaction: discord.Interaction):
        guild = interaction.guild
        
        # Roles setup with UI feedback
        roles = {
            "Organizer": discord.Permissions(administrator=True),
            "Referees": discord.Permissions(manage_messages=True, manage_channels=True),
            "Moderators": discord.Permissions(manage_messages=True),
            "Registered Teams": discord.Permissions(read_messages=True),
            "Spectators": discord.Permissions(read_messages=True, send_messages=False)
        }
        
        status_message = await interaction.followup.send("🔄 Setting up tournament...\n\nCreating roles...")
        existing_roles = [role.name for role in guild.roles]
        for role_name, perms in roles.items():
            if role_name not in existing_roles:
                await guild.create_role(name=role_name, permissions=perms)
        
        # Categories & Channels setup with UI feedback
        await status_message.edit(content="🔄 Setting up tournament...\n✅ Roles created\n\nCreating channels...")
        categories = {
            "🛈 Info": ["rules", "announcements", "schedule", "results"],
            "📝 Registration": ["register-here", "registered-teams"],
            "🎮 Tournament": ["match-info", "proof-screenshots", "scoreboard"],
            "🔊 Voice": ["Lobby 1", "Lobby 2", "Casting Booth"],
            "🛠 Staff": ["referee-room", "staff-chat"]
        }
        
        existing_categories = [cat.name for cat in guild.categories]
        for cat_name, channels in categories.items():
            if cat_name not in existing_categories:
                category = await guild.create_category(cat_name)
                for ch_name in channels:
                    if "Lobby" in ch_name or "Booth" in ch_name:
                        await category.create_voice_channel(ch_name)
                    else:
                        await category.create_text_channel(ch_name)
                        
        await status_message.edit(content="✅ Tournament server setup complete!\n✅ Roles created\n✅ Channels created")

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    bot.add_view(AdminPanel())  # Persistent buttons
    
    # Start background tasks
    if YOUTUBE_RSS:
        check_youtube.start()
    if RSS_FEEDS:
        check_rss.start()
    # Start webserver
    bot.loop.create_task(start_webserver())

# Channel management commands
@bot.command()
@commands.has_permissions(administrator=True)
async def add_post_channel(ctx, channel: discord.TextChannel):
    """Add a channel to the random posting pool"""
    if channel.id in POST_CHANNEL_IDS:
        await ctx.send("⚠️ This channel is already in the random posting pool.")
        return
    POST_CHANNEL_IDS.append(channel.id)
    await ctx.send(f"✅ Added #{channel.name} to posting pool.")

@bot.command()
@commands.has_permissions(administrator=True)
async def remove_post_channel(ctx, channel: discord.TextChannel):
    """Remove a channel from the random posting pool"""
    if channel.id not in POST_CHANNEL_IDS:
        await ctx.send("⚠️ This channel was not in the pool.")
        return
    POST_CHANNEL_IDS.remove(channel.id)
    await ctx.send(f"✅ Removed #{channel.name} from posting pool.")

@bot.command()
@commands.has_permissions(administrator=True)
async def list_post_channels(ctx):
    """List all channels in the random posting pool"""
    if not POST_CHANNEL_IDS:
        await ctx.send("No channels in the posting pool.")
        return
    channels = []
    for chan_id in POST_CHANNEL_IDS:
        channel = bot.get_channel(chan_id)
        if channel:
            channels.append(f"#{channel.name}")
    await ctx.send("📋 Posting pool channels:\n" + "\n".join(channels))

@bot.command()
@commands.has_permissions(administrator=True)
async def add_youtube(ctx, channel_id: str):
    """Add a YouTube channel to monitor (use channel ID)"""
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    if rss_url in YOUTUBE_RSS:
        await ctx.send("⚠️ This YouTube channel is already being monitored.")
        return
    YOUTUBE_RSS.append(rss_url)
    await ctx.send(f"✅ Added YouTube channel to monitoring list.")

@bot.command()
@commands.has_permissions(administrator=True)
async def add_rss(ctx, feed_url: str):
    """Add an RSS feed to monitor"""
    if feed_url in RSS_FEEDS:
        await ctx.send("⚠️ This RSS feed is already being monitored.")
        return
    RSS_FEEDS.append(feed_url)
    await ctx.send(f"✅ Added RSS feed to monitoring list.")

@bot.command()
@commands.has_permissions(administrator=True)
async def admin(ctx):
    """Opens the advanced admin control panel"""
    embed = discord.Embed(
        title="🛠️ Admin Control Panel",
        description="Use the buttons below to manage the server:",
        color=discord.Color.blue()
    )
    
    # Server Management Section
    embed.add_field(
        name="� Server Management",
        value="🔄 Restart Server - Reset server channels\n"
              "🎮 Setup Tournament - Create tournament structure\n"
              "🗑️ Clear Messages - Clean up channels",
        inline=False
    )
    
    # Feed Management Section
    embed.add_field(
        name="📡 Feed Management",
        value="📺 Add YouTube Feed - Monitor YouTube channels\n"
              "📰 Add RSS Feed - Monitor RSS feeds\n"
              "📋 List Feeds - Show monitored feeds",
        inline=False
    )
    
    # Channel Management Section
    embed.add_field(
        name="� Channel Management",
        value="➕ Add Channel - Add to posting pool\n"
              "➖ Remove Channel - Remove from pool\n"
              "📋 List Channels - Show current pool",
        inline=False
    )
    
    await ctx.send(embed=embed, view=AdminPanel())

# =====================
# Command 1: Restart Server (clean basic channels)
# =====================
@bot.command()
@commands.has_permissions(administrator=True)
async def restart_server(ctx):
    guild = ctx.guild

    # সব চ্যানেল ডিলিট
    for channel in guild.channels:
        try:
            await channel.delete()
        except:
            pass

    # নতুন Basic Text Channels
    await guild.create_text_channel("general")
    await guild.create_text_channel("announcements")

    # নতুন Voice Channel
    await guild.create_voice_channel("Voice Lobby")

    await ctx.send("✅ Server cleaned & fresh channels created!")

# =====================
# Command 2: Setup Tournament (Full roles + categories + channels)
# =====================
@bot.command()
@commands.has_permissions(administrator=True)
async def setup_tournament(ctx):
    guild = ctx.guild

    # ---------------------
    # Roles
    # ---------------------
    roles = {
        "Organizer": discord.Permissions(administrator=True),
        "Referees": discord.Permissions(manage_messages=True, manage_channels=True),
        "Moderators": discord.Permissions(manage_messages=True),
        "Registered Teams": discord.Permissions(read_messages=True),
        "Spectators": discord.Permissions(read_messages=True, send_messages=False)
    }

    existing_roles = [role.name for role in guild.roles]
    for role_name, perms in roles.items():
        if role_name not in existing_roles:
            await guild.create_role(name=role_name, permissions=perms)

    # ---------------------
    # Categories & Channels
    # ---------------------
    categories = {
        "🛈 Info": ["rules", "announcements", "schedule", "results"],
        "📝 Registration": ["register-here", "registered-teams"],
        "🎮 Tournament": ["match-info", "proof-screenshots", "scoreboard"],
        "🔊 Voice": ["Lobby 1", "Lobby 2", "Casting Booth"],
        "🛠 Staff": ["referee-room", "staff-chat"]
    }

    existing_categories = [cat.name for cat in guild.categories]

    for cat_name, channels in categories.items():
        if cat_name not in existing_categories:
            category = await guild.create_category(cat_name)
            for ch_name in channels:
                if "Lobby" in ch_name or "Booth" in ch_name:
                    await category.create_voice_channel(ch_name)
                else:
                    await category.create_text_channel(ch_name)

    await ctx.send("✅ Tournament server setup complete!")

# =====================
# Command 3: Delete Chat Only
# =====================
@bot.command()
@commands.has_permissions(administrator=True)
async def clear_chat(ctx, limit: int = 100):
    """
    Server এর সকল Text Channel থেকে শেষ N messages delete করবে।
    Usage: !clear_chat 50
    Default = 100 messages
    """
    for channel in ctx.guild.text_channels:
        try:
            deleted = await channel.purge(limit=limit)
            print(f"✅ Deleted {len(deleted)} messages in #{channel.name}")
        except Exception as e:
            print(f"⚠️ Cannot delete messages in #{channel.name}: {e}")
    await ctx.send(f"✅ Cleared last {limit} messages from all text channels.")
@commands.has_permissions(administrator=True)
async def clear_chat(ctx, limit: int = 1000):
    """
    Server এর সকল Text Channel থেকে শেষ N messages delete করবে।
    Usage: !clear_chat 50
    Default = 100 messages
    """
    for channel in ctx.guild.text_channels:
        try:
            deleted = await channel.purge(limit=limit)
            print(f"✅ Deleted {len(deleted)} messages in #{channel.name}")
        except Exception as e:
            print(f"⚠️ Cannot delete messages in #{channel.name}: {e}")
    await ctx.send(f"✅ Cleared last {limit} messages from all text channels.")

bot.run(TOKEN)
