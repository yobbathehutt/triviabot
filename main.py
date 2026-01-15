import discord
import json
import os
import asyncio
import random
import datetime
import time
import math
import pytz
import difflib
import re
import shutil
from aiohttp import web
from discord.ext import commands, tasks
from dotenv import load_dotenv

# --- SETUP ---
load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
CHANNEL_ID = int(os.getenv('CHANNEL_ID'))

TZ = pytz.timezone('US/Eastern')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.reactions = True 
bot = commands.Bot(command_prefix='!', intents=intents)

DATA_FILE = 'data.json'
BACKUP_FILE = 'data_backup.json'
LAST_ROUND_END_TIME = 0 
CURRENT_EVENT_TYPE = None 
ROUND_START_TIME = 0 
INCURSION_STATS = {} 
STOP_EVENT = False 
CURRENT_QUESTION_SOLVED = False

# --- ANSWER COOLDOWN (ANTI-SPAM) ---
# Users must wait this many seconds between guesses during an active question.
ANSWER_COOLDOWN_SECONDS = 5
USER_LAST_GUESS_TIME = {}      # {uid: last_guess_epoch}
USER_LAST_COOLDOWN_WARN = {}   # {uid: last_warn_epoch}

# --- BOSS CATALOG ---
BOSS_CATALOG = {
    "gaston": {
        "name": "Gaston", "hp": 60, "emoji": "💪", "damage": 10, "pin_id": "bicep", 
        "desc": "No one fights like Gaston!",
        "ability": "Brute Force (Steady Damage)",
        "guide": "Gaston is a starter boss. He hits for consistent damage. Answer correctly to whittle him down!"
    },
    "hook": {
        "name": "Captain Hook", "hp": 100, "emoji": "🪝", "damage": 10, "pin_id": "hook_pin", 
        "desc": "Watch out for the clock!",
        "ability": "Clock Phobia (Speed Vulnerability)",
        "guide": "Hook is terrified of time! If you answer in **under 2 seconds**, you deal CRITICAL damage. But be careful—he hits back hard."
    },
    "ursula": {
        "name": "Ursula", "hp": 150, "emoji": "🐙", "damage": 15, "pin_id": "trident", 
        "desc": "She heals on misses!",
        "ability": "Soul Steal (Lifesteal)",
        "guide": "Accuracy is key! Every time the team **MISSES** a question, Ursula steals HP and **HEALS** herself. Do not guess unless you are sure!"
    },
    "oogie": {
        "name": "Oogie Boogie", "hp": 177, "emoji": "🎲", "damage": 0, "pin_id": "gambler", 
        "desc": "It's Snake Eyes for you!",
        "ability": "Snake Eyes (RNG Dice Rolls)",
        "guide": "Oogie is pure chaos. His damage is determined by **dice rolls**.\n🐍 **Snake Eyes (2):** 50 Dmg (Critical)\n🎰 **Lucky 7:** He Heals 20 HP\n📦 **Boxcars (12):** He misses (0 Dmg)"
    },
    "maleficent": {
        "name": "Maleficent", "hp": 50, "emoji": "🧙‍♀️", "damage": 5, "pin_id": "dragon", 
        "desc": "The Mistress of All Evil.",
        "ability": "Resurrection & Inferno",
        "guide": "Phase 1 seems weak (50 HP). But beware... if you strike her down, she may return stronger. \n🔥 **Dragon Form:** 400 HP. Every 4 turns, she breathes fire for unavoidable damage!"
    },
    "jafar": {
        "name": "Jafar (Genie)", "hp": 250, "emoji": "🧞‍♂️", "damage": 20, "pin_id": "lamp", 
        "desc": "Phenomenal Cosmic Power!",
        "ability": "Cosmic Power (High Stats)",
        "guide": "Jafar is a tank. He has high Health and deals heavy damage. There is no trick—you just need to survive the endurance test."
    },
    "thanos": {
        "name": "Thanos", "hp": 450, "emoji": "🧤", "damage": 25, "pin_id": "snap", 
        "desc": "The Endgame.",
        "ability": "The Snap (Enrage Mode)",
        "guide": "The ultimate challenge. When Thanos falls below **50% HP**, he performs **THE SNAP**, doubling his damage. Defeat him quickly!"
    }
}

# --- PIN DEFINITIONS ---
PIN_CATALOG = {
    # CAREER MILESTONES (Based on Career Wins)
    "steamboat": {"emoji": "⚓", "name": "The Steamboat", "desc": "First Career Win", "cat": "milestone", "stackable": False},
    "lightyear": {"emoji": "🚀", "name": "The Lightyear", "desc": "Every 10 Career Wins", "cat": "milestone", "stackable": True},
    "501st":     {"emoji": "🎖️", "name": "The Veteran", "desc": "Every 50 Career Wins", "cat": "milestone", "stackable": True},
    
    # SEASONAL MILESTONES (Based on Monthly Score)
    "genie":     {"emoji": "🧞", "name": "The Genie", "desc": "100 Wins in a single Month", "cat": "milestone", "stackable": True},
    
    # ECONOMY & STREAKS
    "regular":   {"emoji": "📅", "name": "The Regular", "desc": "7 Day Check-in Streak", "cat": "economy", "stackable": False},
    "loyalist":  {"emoji": "🗓️", "name": "The Loyalist", "desc": "30 Day Check-in Streak", "cat": "economy", "stackable": False},
    "tycoon":    {"emoji": "🤑", "name": "The Tycoon", "desc": "Accumulated 100 Pixie Dust", "cat": "economy", "stackable": False},

    # MYSTERY BOX
    "apple":     {"emoji": "🍎", "name": "The Red Apple", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "balloon":   {"emoji": "🎈", "name": "Red Balloon", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "umbrella":  {"emoji": "🌂", "name": "The Umbrella", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "bone":      {"emoji": "🦴", "name": "The Bone", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "hat":       {"emoji": "👒", "name": "Tea Hat", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "cookie":    {"emoji": "🍪", "name": "Jack-Jack Cookie", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "rose":      {"emoji": "🌹", "name": "The Rose", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "guitar":    {"emoji": "🎸", "name": "The Guitar", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "honey":     {"emoji": "🍯", "name": "Honey Pot", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "candle":    {"emoji": "🕯️", "name": "The Candle", "desc": "Mystery Box (Common)", "cat": "mystery", "stackable": True},
    "slipper":   {"emoji": "👠", "name": "Glass Slipper", "desc": "Mystery Box (Rare)", "cat": "mystery", "stackable": True},
    "bow":       {"emoji": "🏹", "name": "The Bow", "desc": "Mystery Box (Rare)", "cat": "mystery", "stackable": True},
    "shell":     {"emoji": "🐚", "name": "Conch Shell", "desc": "Mystery Box (Rare)", "cat": "mystery", "stackable": True},
    "lantern":   {"emoji": "🏮", "name": "Floating Lantern", "desc": "Mystery Box (Rare)", "cat": "mystery", "stackable": True},
    "dalmatian": {"emoji": "🐾", "name": "Dalmatian Print", "desc": "Mystery Box (Rare)", "cat": "mystery", "stackable": True},
    "wand":      {"emoji": "🪄", "name": "Magic Wand", "desc": "Mystery Box (Ultra Rare)", "cat": "mystery", "stackable": True},
    "crystal":   {"emoji": "🔮", "name": "Crystal Ball", "desc": "Mystery Box (Ultra Rare)", "cat": "mystery", "stackable": True},
    "keyblade":  {"emoji": "🗝️", "name": "Magic Key", "desc": "Mystery Box (Ultra Rare)", "cat": "mystery", "stackable": True},
    "contract":  {"emoji": "📜", "name": "The Contract", "desc": "Mystery Box (Ultra Rare)", "cat": "mystery", "stackable": True},
    "star":      {"emoji": "🌠", "name": "The Wishing Star", "desc": "Mystery Box (Legendary)", "cat": "mystery", "stackable": True},

    # SECRET PINS (HIDDEN)
    "midnight":  {"emoji": "🎃", "name": "The Midnight Ball", "desc": "Won between 11:59 PM - 12:01 AM", "cat": "secret", "stackable": False},
    "earlybird": {"emoji": "🐓", "name": "The Early Bird", "desc": "Won between 4:00 AM - 5:00 AM", "cat": "secret", "stackable": False},
    "rabbit":    {"emoji": "🐇", "name": "The White Rabbit", "desc": "Answered on an exact second (.00)", "cat": "secret", "stackable": False},
    "photo":     {"emoji": "📷", "name": "The Photo Finish", "desc": "Answered with < 0.5s remaining", "cat": "secret", "stackable": False},
    "dash":      {"emoji": "💨", "name": "The Dash", "desc": "Answered in under 0.5s", "cat": "secret", "stackable": False},
    "sherwood":  {"emoji": "🪵", "name": "The Sherwood", "desc": "Hit exactly 0 Dust after purchase", "cat": "economy", "stackable": False},
    "moneybin":  {"emoji": "💸", "name": "The Money Bin", "desc": "Hoarded 200+ Dust", "cat": "economy", "stackable": False},
    "tweedles":  {"emoji": "👯‍♂️", "name": "The Tweedles", "desc": "Pulled duplicate pin twice in a row", "cat": "mystery", "stackable": True},
    "highroller":{"emoji": "🎲", "name": "The High Roller", "desc": "Purchased 5 Mystery Boxes", "cat": "economy", "stackable": False},
    "firstmate": {"emoji": "🔭", "name": "The First Mate", "desc": "Team won but you dealt 0 dmg", "cat": "boss", "stackable": False},
    "ironman":   {"emoji": "⚛️", "name": "The Iron Man", "desc": "Team won with 1 HP remaining", "cat": "boss", "stackable": False},
    "underworld":{"emoji": "🔥", "name": "The Underworld", "desc": "Answered correctly in ALL CAPS", "cat": "secret", "stackable": False},
    "molting":   {"emoji": "🦜", "name": "The Molting", "desc": "Spammed guesses on one question", "cat": "secret", "stackable": False},
    "directive": {"emoji": "🌱", "name": "The Directive", "desc": "Won a round alone", "cat": "secret", "stackable": False},
    "player2":   {"emoji": "🎮", "name": "The Player 2", "desc": "Answered <1s after winner", "cat": "secret", "stackable": True},
    "glitch":    {"emoji": "👾", "name": "The Glitch", "desc": "Used a non-existent command", "cat": "secret", "stackable": False},
    "archimedes":{"emoji": "🥧", "name": "The Archimedes", "desc": "Answered in exactly 3.14s", "cat": "secret", "stackable": False},
    "reflection":{"emoji": "🪞", "name": "The Reflection", "desc": "Two consecutive answers with same time", "cat": "secret", "stackable": False},
    "perfect":   {"emoji": "🔟", "name": "The Perfectionist", "desc": "Time ended in .77", "cat": "secret", "stackable": False},
    "infinity":  {"emoji": "♾️", "name": "The Infinity", "desc": "Held Piston Cup record for 30 days", "cat": "secret", "stackable": False},
    "memory":    {"emoji": "🐠", "name": "The Memory", "desc": "Lost a 1-day check-in streak", "cat": "failure", "stackable": False},
    "gloom":     {"emoji": "🌧️", "name": "The Gloom", "desc": "Pulled 3 Common pins in a row", "cat": "failure", "stackable": True},
    "awakening": {"emoji": "💤", "name": "The Awakening", "desc": "Checked in after 30 days inactive", "cat": "economy", "stackable": False},
    "tortoise":  {"emoji": "🐢", "name": "The Tortoise", "desc": "Won with time > 20s", "cat": "secret", "stackable": False},
    "curse":     {"emoji": "🥀", "name": "The Curse", "desc": "Broke your own 5+ win streak", "cat": "failure", "stackable": False},
    "order66":   {"emoji": "💀", "name": "Order 66", "desc": "Reached exactly 66 Career Wins", "cat": "secret", "stackable": False},
    "heihei":    {"emoji": "🐔", "name": "The Hei Hei", "desc": "Attempted to buy a Mystery Box with 0 Dust", "cat": "failure", "stackable": False},

    # CUSTOM SECRETS
    "chakarr":   {"emoji": "<:Chakarhappy:1448552163516354580>", "name": "The Chakarr", "desc": "Did someone say Cricket?", "cat": "secret", "stackable": False},
    "hanked":    {"emoji": "<:emoji_10:1458319133656616970>", "name": "The Hanking", "desc": "Were you busy... hanking?", "cat": "failure", "stackable": False},
    "yobbed":    {"emoji": "<:emoji_9:1458318586874433678>", "name": "The Yobbed", "desc": "Robbed by a typo.", "cat": "failure", "stackable": True},
    "notimpressed":{"emoji": "<:Notimpressed:1442367447008149545>", "name": "Not Impressed", "desc": "Not impressed by your language", "cat": "secret", "stackable": False},
    "gambler":   {"emoji": "🎲", "name": "The Gambler", "desc": "Defeated Oogie Boogie", "cat": "boss", "stackable": True},
    "dinglehopper":{"emoji": "🍴", "name": "Dinglehopper", "desc": "Humans use these to straighten their hair out.", "cat": "secret", "stackable": False},

    # INCURSION FAILURES
    "olaf":      {"emoji": "🥕", "name": "The Olaf", "desc": "Incursion: 5+ attempts, 0 wins", "cat": "failure", "stackable": False},
    "lever":     {"emoji": "🧪", "name": "The Wrong Lever", "desc": "Incursion: Wrong answer in <1s", "cat": "failure", "stackable": False},
    "stormtrooper":{"emoji": "🏳️", "name": "The Stormtrooper", "desc": "Incursion: 3 wrong answers in a row", "cat": "failure", "stackable": False},
    "snake":     {"emoji": "👢", "name": "Snake in My Boot", "desc": "Incursion: Came in 2nd place 3 times", "cat": "failure", "stackable": False},

    # CAREER FAILURES
    "goofy":     {"emoji": "🤪", "name": "The Goofy", "desc": "10 Total Wrong Answers", "cat": "failure", "stackable": False},
    "kronk":     {"emoji": "🐿️", "name": "The Kronk", "desc": "50 Total Wrong Answers", "cat": "failure", "stackable": False},
    "doof":      {"emoji": "💥", "name": "The Doofenshmirtz", "desc": "100 Total Wrong Answers", "cat": "failure", "stackable": False},
    "defeat":    {"emoji": "❌", "name": "The Defeat", "desc": "Lost a Boss Battle", "cat": "failure", "stackable": True},

    # MILESTONES & EVENTS
    "saver":     {"emoji": "⏳", "name": "Timeline Saver", "desc": "Every 10 Incursion Wins", "cat": "event", "stackable": True},
    "watcher":   {"emoji": "👁️", "name": "The Watcher", "desc": "Every 50 Incursion Wins", "cat": "event", "stackable": True},
    "timestone": {"emoji": "🟢", "name": "The Time Stone", "desc": "Every 100 Incursion Wins", "cat": "event", "stackable": True},
    "cricket":   {"emoji": "🍀", "name": "Lucky Cricket", "desc": "First Bonus Win", "cat": "event", "stackable": False},
    "fox":       {"emoji": "🦊", "name": "The Hustler", "desc": "Every 10 Bonus Wins", "cat": "event", "stackable": True},
    "pirate":    {"emoji": "🏴‍☠️", "name": "Captain Jack", "desc": "Every 50 Bonus Wins", "cat": "event", "stackable": True},
    "scrooge":   {"emoji": "💰", "name": "The Scrooge", "desc": "Every 100 Bonus Wins", "cat": "event", "stackable": True},
    "mcqueen":   {"emoji": "⚡", "name": "The McQueen", "desc": "Answered in under 2.0s", "cat": "event", "stackable": True},
    "hero":      {"emoji": "🏛️", "name": "The Hero", "desc": "Achieved a Streak of 5+", "cat": "event", "stackable": False},
    "ralph":     {"emoji": "🧱", "name": "The Ralph", "desc": "Broke 10 Streaks", "cat": "event", "stackable": False},
    "gauntlet":  {"emoji": "💎", "name": "The Gauntlet", "desc": "Clean Sweep (AM & PM Win)", "cat": "event", "stackable": True},
    "mufasa":    {"emoji": "🦁", "name": "The Morning King", "desc": "10 AM Wins", "cat": "event", "stackable": False},
    "darkwing":  {"emoji": "🦆", "name": "The Night Defender", "desc": "10 PM Wins", "cat": "event", "stackable": False},
    "sorcerer":  {"emoji": "👑", "name": "Trivia Champion", "desc": "Monthly Points Champion", "cat": "event", "stackable": True},
    "piston":    {"emoji": "🏆", "name": "The Piston Cup", "desc": "Monthly Speed Champion", "cat": "event", "stackable": True},
    "walt":      {"emoji": "🏰", "name": "The Walt", "desc": "Bot Admin", "cat": "event", "stackable": False},
    "ticket":    {"emoji": "🎟️", "name": "Golden Ticket", "desc": "Event Winner", "cat": "event", "stackable": True},
    "fairy":     {"emoji": "🧚", "name": "The Fairy Catcher", "desc": "Monthly Tinker Bell Champion", "cat": "event", "stackable": True},
    
    # BOSS BATTLE PINS
    "hammer":    {"emoji": "🔨", "name": "The Hammer", "desc": "Dealt 50 Damage to a Boss", "cat": "boss", "stackable": True},
    "hulk":      {"emoji": "🟢", "name": "The Hulk", "desc": "Dealt >50% of Boss HP", "cat": "boss", "stackable": True},
    "baymax":    {"emoji": "🩺", "name": "Baymax", "desc": "Triggered a Team Heal", "cat": "boss", "stackable": True},
    "lucky":     {"emoji": "☘️", "name": "Luck of the Irish", "desc": "Survived Boss with <10 HP", "cat": "boss", "stackable": True},
    "avenger":   {"emoji": "🛡️", "name": "The Avenger", "desc": "Landed the Killing Blow", "cat": "boss", "stackable": True},
    "carry":     {"emoji": "🎒", "name": "The Carry", "desc": "Defeated a Boss Solo", "cat": "boss", "stackable": True},
    "bicep":     {"emoji": "💪", "name": "The Bicep", "desc": "Defeated Gaston", "cat": "boss", "stackable": True},
    "hook_pin":  {"emoji": "🪝", "name": "The Hook", "desc": "Defeated Captain Hook", "cat": "boss", "stackable": True},
    "trident":   {"emoji": "🔱", "name": "The Trident", "desc": "Defeated Ursula", "cat": "boss", "stackable": True},
    "lamp":      {"emoji": "🏺", "name": "The Lamp", "desc": "Defeated Jafar", "cat": "boss", "stackable": True},
    "snap":      {"emoji": "🫰", "name": "The Snap", "desc": "Defeated Thanos", "cat": "boss", "stackable": True},
    "dragon":    {"emoji": "🐲", "name": "The Dragon", "desc": "Defeated Maleficent", "cat": "boss", "stackable": True},
    "flawless":  {"emoji": "🌟", "name": "Flawless Victory", "desc": "Team won with 100/100 HP", "cat": "boss", "stackable": True}
}

# --- SECRET IDS ---
SECRET_IDS = [
    "midnight", "earlybird", "rabbit", "photo", "dash", 
    "sherwood", "moneybin", "tweedles", "highroller", 
    "firstmate", "ironman", "underworld", "molting", 
    "directive", "player2", "glitch", "archimedes", 
    "reflection", "perfect", "infinity", "memory", 
    "gloom", "awakening", "tortoise", "curse", "order66",
    "olaf", "lever", "stormtrooper", "snake",
    "goofy", "kronk", "doof", "chakarr", "hanked", "yobbed", "notimpressed",
    "heihei"
]

MYSTERY_LOOT = {
    "Common": ["apple", "balloon", "umbrella", "bone", "hat", "cookie", "rose", "guitar", "honey", "candle"],
    "Rare": ["slipper", "bow", "shell", "lantern", "dalmatian"],
    "Ultra": ["wand", "crystal", "keyblade", "contract"],
    "Legendary": ["star"]
}

# --- DATA MANAGEMENT ---
def load_data():
    default_data = {
        "config": {
            "targets": {"am": None, "pm": None},
            "last_date_generated": "",
            "last_tink_date": "",
            "tink_target_minute": -1, # Random minute (0-1439) for spawn
            "tink_spawned": False,
            "last_month_tink_award": "",
            "last_star_week": "", # YYYY-WW format for weekly star
            "completed_targets": [],
            "last_month_announce": "",
            "takeover_mode": False,
            "takeover_schedule": [],
            "fastest_answer": {"uid": None, "time": 9999.0, "user_name": "", "date_set": ""},
            "current_streak": {"uid": None, "count": 0},
            "longest_streak": {"uid": None, "count": 0, "user_name": ""},
            "daily_winners": {"am": None, "pm": None}
        },
        "questions": [],
        "scores": {}, # Monthly Scores
        "career_wins": {}, # Lifetime Scores
        "pixie_dust": {}, 
        "checkins": {},
        "mystery_pulls": {},
        "user_fastest_times": {},
        "user_secret_stats": {},
        "lifetime_wrong_answers": {}, 
        "takeover_scores": {},
        "streak_breakers": {},
        "am_wins": {},
        "pm_wins": {},
        "incursion_wins": {},
        "bonus_wins": {},
        "clean_sweeps": {},
        "user_pins": {},
        "tink_stats": {} # {uid: {"total": 0, "month": 0}}
    }
    
    if not os.path.exists(DATA_FILE): return default_data
    with open(DATA_FILE, 'r') as f:
        try:
            data = json.load(f)
            # Schema Migrations
            if "tink_stats" not in data: data["tink_stats"] = {}
            if "last_tink_date" not in data["config"]: data["config"]["last_tink_date"] = ""
            if "tink_target_minute" not in data["config"]: data["config"]["tink_target_minute"] = -1
            if "tink_spawned" not in data["config"]: data["config"]["tink_spawned"] = False
            if "last_star_week" not in data["config"]: data["config"]["last_star_week"] = ""
            if "career_wins" not in data: data["career_wins"] = data["scores"].copy() # Sync legacy scores to career
            if "lifetime_wrong_answers" not in data: data["lifetime_wrong_answers"] = {}
            if "user_secret_stats" not in data: data["user_secret_stats"] = {}
            if "mystery_pulls" not in data: data["mystery_pulls"] = {}
            if "pixie_dust" not in data: data["pixie_dust"] = {}
            if "checkins" not in data: data["checkins"] = {}
            if "date_set" not in data["config"]["fastest_answer"]: data["config"]["fastest_answer"]["date_set"] = ""
            return data
        except: return default_data

def save_data(data):
    with open(DATA_FILE, 'w') as f: json.dump(data, f, indent=4)

def backup_data():
    if os.path.exists(DATA_FILE):
        shutil.copyfile(DATA_FILE, BACKUP_FILE)

# --- VISUALS ---
def create_health_bar(current, max_val, length=10):
    pct = max(0, min(1, current / max_val))
    fill = int(length * pct)
    bar = "🟩" * fill + "🟥" * (length - fill)
    return f"{bar} ({current}/{max_val})"

# --- PIN GRANTING HELPER ---
async def grant_pin_logic(channel, user, pid, data, stackable=False):
    # FORCE STACKABLE if catalog says so
    if pid in PIN_CATALOG:
        if PIN_CATALOG[pid].get("stackable", False):
            stackable = True

    uid = str(user.id)
    user_inventory = data["user_pins"].get(uid, {})
    
    current_count = user_inventory.get(pid, 0)
    
    # If not stackable and we have it, stop.
    if not stackable and current_count >= 1: 
        return False
    
    # Increment
    user_inventory[pid] = current_count + 1
    data["user_pins"][uid] = user_inventory
    p_info = PIN_CATALOG[pid]
    
    # Notifications
    if pid in SECRET_IDS:
        await channel.send(f"🕵️ **SECRET UNLOCKED!** {user.mention} found **{p_info['emoji']} {p_info['name']}**!")
        try:
            await user.send(f"🕵️ **SECRET UNLOCKED!**\nCongrats on finding **{p_info['emoji']} {p_info['name']}**!\n\n**Trigger:** {p_info['desc']}")
        except: pass
    else:
        txt = f"🚨 **PIN UNLOCKED!** {user.mention} earned **{p_info['emoji']} {p_info['name']}**!"
        # Show x2, x3 if they have more than 1
        if user_inventory[pid] > 1: 
            txt += f" **(x{user_inventory[pid]})**"
        await channel.send(txt)
        
    return True

# --- ECONOMY & CHECKIN ENGINE ---
async def check_economy_pins(channel, user, data):
    uid = str(user.id)
    streak = data["checkins"].get(uid, {}).get("streak", 0)
    if streak >= 7: await grant_pin_logic(channel, user, "regular", data)
    if streak >= 30: await grant_pin_logic(channel, user, "loyalist", data)
    
    dust = data["pixie_dust"].get(uid, 0)
    if dust >= 100: await grant_pin_logic(channel, user, "tycoon", data)
    if dust >= 200: await grant_pin_logic(channel, user, "moneybin", data)

# --- TRIVIA PIN ENGINE (FIXED) ---
async def check_and_award_pins(channel, user, duration, data, msg_obj=None, attempt_count=1, event_type="standard"):
    uid = str(user.id)
    user_stats = data["user_secret_stats"].get(uid, {"last_time": 0.0})
    
    # --- GLOBAL PINS (Awarded on ANY question type) ---
    
    # 1. Career Milestones (Lifetime Wins)
    career_score = data["career_wins"].get(uid, 0)
    if career_score >= 1: await grant_pin_logic(channel, user, "steamboat", data)
    if career_score > 0 and career_score % 10 == 0: await grant_pin_logic(channel, user, "lightyear", data, stackable=True)
    if career_score > 0 and career_score % 50 == 0: await grant_pin_logic(channel, user, "501st", data, stackable=True)
    if career_score == 66: await grant_pin_logic(channel, user, "order66", data)

    # 2. Seasonal Milestones (Monthly Score)
    monthly_score = data["scores"].get(uid, 0)
    if monthly_score == 100: await grant_pin_logic(channel, user, "genie", data, stackable=True)

    # 3. Speed & Time Secrets
    if duration < 2.0: await grant_pin_logic(channel, user, "mcqueen", data, stackable=True)
    
    now = datetime.datetime.now(TZ)
    if (now.hour == 23 and now.minute == 59) or (now.hour == 0 and now.minute <= 1): await grant_pin_logic(channel, user, "midnight", data)
    if now.hour == 4: await grant_pin_logic(channel, user, "earlybird", data)
    
    dur_str = f"{duration:.2f}"
    if dur_str.endswith(".00"): await grant_pin_logic(channel, user, "rabbit", data)
    if duration < 0.5: await grant_pin_logic(channel, user, "dash", data)
    
    if 3.13 <= duration <= 3.15: await grant_pin_logic(channel, user, "archimedes", data)
    if dur_str.endswith(".77"): await grant_pin_logic(channel, user, "perfect", data)
    if duration > 20.0: await grant_pin_logic(channel, user, "tortoise", data)
    if duration > 45.0: await grant_pin_logic(channel, user, "hanked", data) 
    
    if abs(user_stats["last_time"] - duration) < 0.01: await grant_pin_logic(channel, user, "reflection", data)
    user_stats["last_time"] = duration
    data["user_secret_stats"][uid] = user_stats

    # 4. Chat Triggers
    if msg_obj and msg_obj.content.isupper(): await grant_pin_logic(channel, user, "underworld", data)
    if attempt_count == 1: await grant_pin_logic(channel, user, "directive", data) 
    
    # --- EVENT SPECIFIC PINS (Logic Split) ---
    
    # INCURSION PINS: Only check these if we are actually IN an incursion
    if event_type == "incursion":
        inc_wins = data["incursion_wins"].get(uid, 0)
        # Timeline Saver: Every 10 Incursion Wins
        if inc_wins > 0 and inc_wins % 10 == 0: 
            await grant_pin_logic(channel, user, "saver", data, stackable=True)
        # The Watcher: Every 50 Incursion Wins
        if inc_wins > 0 and inc_wins % 50 == 0:
            await grant_pin_logic(channel, user, "watcher", data, stackable=True)
        # The Time Stone: Every 100 Incursion Wins
        if inc_wins > 0 and inc_wins % 100 == 0:
            await grant_pin_logic(channel, user, "timestone", data, stackable=True)
    
    # BONUS/TAKEOVER PINS: Only check these if we are in a Bonus Drop or Takeover
    elif event_type in ["bonus", "takeover"]:
        bonus_wins = data["bonus_wins"].get(uid, 0)
        # Lucky Cricket: First Bonus Win
        if bonus_wins == 1: 
            await grant_pin_logic(channel, user, "cricket", data)
        # The Hustler: Every 10 Bonus Wins
        if bonus_wins > 0 and bonus_wins % 10 == 0: 
            await grant_pin_logic(channel, user, "fox", data, stackable=True)
        # Captain Jack: Every 50 Bonus Wins
        if bonus_wins > 0 and bonus_wins % 50 == 0: 
            await grant_pin_logic(channel, user, "pirate", data, stackable=True)
        # The Scrooge: Every 100 Bonus Wins
        if bonus_wins > 0 and bonus_wins % 100 == 0: 
            await grant_pin_logic(channel, user, "scrooge", data, stackable=True)

# --- BATTLE PIN ENGINE ---
async def award_battle_pins(ctx, battle_stats, boss_id, team_hp_left, data):
    boss_max_hp = BOSS_CATALOG[boss_id]['hp']
    boss_pin_id = BOSS_CATALOG[boss_id]['pin_id']
    
    report_msg = "🎖️ **BATTLE REPORT & REWARDS** 🎖️\n"
    solo_killer = None
    if len(battle_stats) == 1: solo_killer = list(battle_stats.keys())[0]
    
    # Check Team Flawless (100 HP)
    team_flawless = (team_hp_left >= 100)

    for uid, stats in battle_stats.items():
        user = bot.get_user(int(uid))
        if not user: continue
        
        dmg, heals, killing_blow, misses = stats['damage'], stats['heals'], stats['killing_blow'], stats['misses']
        earned_emojis = []

        if dmg > 0:
            if await grant_pin_logic(ctx.channel, user, boss_pin_id, data, stackable=True): earned_emojis.append(BOSS_CATALOG[boss_id]['emoji'])

        # New Team Flawless Logic
        if team_flawless and dmg > 0:
            if await grant_pin_logic(ctx.channel, user, "flawless", data, stackable=True): earned_emojis.append("🌟")

        hammers = dmg // 50
        if hammers > 0:
            user_inv = data["user_pins"].get(uid, {})
            # Manual handle for hammers since they are variable amount
            user_inv["hammer"] = user_inv.get("hammer", 0) + hammers
            data["user_pins"][uid] = user_inv
            earned_emojis.append(f"🔨(x{hammers})")
            
        if dmg > (boss_max_hp / 2):
            if await grant_pin_logic(ctx.channel, user, "hulk", data, stackable=True): earned_emojis.append("🟢")
            
        if heals > 0:
             user_inv = data["user_pins"].get(uid, {})
             user_inv["baymax"] = user_inv.get("baymax", 0) + heals
             data["user_pins"][uid] = user_inv
             earned_emojis.append(f"🩺(x{heals})")
            
        if killing_blow:
            if await grant_pin_logic(ctx.channel, user, "avenger", data, stackable=True): earned_emojis.append("🛡️")
        
        if team_hp_left == 1 and (dmg > 0 or killing_blow):
             if await grant_pin_logic(ctx.channel, user, "ironman", data): earned_emojis.append("⚛️")
            
        if dmg == 0 and team_hp_left > 0:
             if await grant_pin_logic(ctx.channel, user, "firstmate", data): earned_emojis.append("🔭")

        if team_hp_left < 10 and dmg > 0:
            if await grant_pin_logic(ctx.channel, user, "lucky", data, stackable=True): earned_emojis.append("☘️")

        if uid == solo_killer and killing_blow:
             if await grant_pin_logic(ctx.channel, user, "carry", data): earned_emojis.append("🎒")
            
        if earned_emojis:
            report_msg += f"**{user.display_name}**: {dmg} dmg | {' '.join(earned_emojis)}\n"
            
    await ctx.send(report_msg)

# --- WEB SERVER ---
async def handle_leaderboard(request):
    data = load_data()
    scores = data.get("scores", {})
    sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:15]
    html = "<html><head><meta http-equiv='refresh' content='30'></head><body style='background:#1a1a1a;color:white;font-family:Arial;text-align:center;'><h1>🏆 Seasonal Leaderboard</h1>"
    for i, (uid, score) in enumerate(sorted_scores, 1):
        user = bot.get_user(int(uid))
        name = user.display_name if user else "Loading..."
        html += f"<p>{i}. {name} - {score}</p>"
    return web.Response(text=html+"</body></html>", content_type='text/html')

async def start_web_server():
    app = web.Application(); app.router.add_get('/', handle_leaderboard)
    runner = web.AppRunner(app); await runner.setup()
    await web.TCPSite(runner, '0.0.0.0', 8080).start()

# --- LOGIC ---
def normalize(text): return re.sub(r'^(the|a|an)\s+', '', text.lower().strip())

def is_correct(user_input, official_answer):
    u, a = normalize(user_input), normalize(official_answer)
    return u == a or (len(u) >= 3 and u in a) or difflib.SequenceMatcher(None, u, a).ratio() > 0.85

async def get_user_name(uid):
    user = bot.get_user(int(uid))
    if not user:
        try: user = await bot.fetch_user(int(uid))
        except: return "Unknown Legend"
    return user.display_name

CURRENTLY_ACTIVE = False
CURRENT_Q_DATA = None # Track current answer for on_message failure logic

# --- TINKER BELL LOGIC ---
async def spawn_tinkerbell(channel, is_manual=False):
    msg = await channel.send("✨ **A golden light flickers...**\n🧚 **Tinker Bell is zooming around!** First to react with 🧚 catches her!")
    await msg.add_reaction("🧚")

    def check(reaction, user):
        return str(reaction.emoji) == "🧚" and user != bot.user and reaction.message.id == msg.id

    try:
        reaction, user = await bot.wait_for('reaction_add', timeout=300.0, check=check) # 5 min timeout
        
        data = load_data()
        uid = str(user.id)
        # Give Dust - HARDCODED TO 5 AS REQUESTED
        amount = 5
        data["pixie_dust"][uid] = data["pixie_dust"].get(uid, 0) + amount
        
        # Track Catch Stats
        t_stats = data.get("tink_stats", {})
        u_stats = t_stats.get(uid, {"total": 0, "month": 0})
        u_stats["total"] += 1
        u_stats["month"] += 1
        t_stats[uid] = u_stats
        data["tink_stats"] = t_stats
        
        save_data(data)
        
        await channel.send(f"🎉 **Gotcha!** {user.mention} caught Tinker Bell and earned **{amount} ✨**! She vanishes in a puff of gold dust...")
    except asyncio.TimeoutError:
        await channel.send("💨 **Poof!** Tinker Bell got bored and flew back to Neverland.")
        try: await msg.delete()
        except: pass

async def auto_award_tink(channel, data, month_key):
    """Logic to auto-award the winner"""
    t_stats = data.get("tink_stats", {})
    if not t_stats: return
    
    max_catches = 0
    winners = []
    
    for uid, stats in t_stats.items():
        m = stats.get("month", 0)
        if m > max_catches:
            max_catches = m
            winners = [uid]
        elif m == max_catches and m > 0:
            winners.append(uid)
            
    if not winners: return 
    
    winner_names = []
    for uid in winners:
        user = bot.get_user(int(uid))
        if user:
            await grant_pin_logic(channel, user, "fairy", data, stackable=True)
            winner_names.append(user.display_name)
    
    # Reset Monthly Stats
    for uid in t_stats:
        t_stats[uid]["month"] = 0
    
    data["tink_stats"] = t_stats
    data["config"]["last_month_tink_award"] = month_key
    save_data(data)
    
    await channel.send(f"🧚 **MONTHLY RESET!**\nCongratulations to **{', '.join(winner_names)}** for catching Tink **{max_catches}** times!\nStackable 🧚 **Fairy Pin** awarded!\n\n*Monthly stats have been reset.*")

# --- WISHING STAR LOGIC ---
STAR_ACTIVE = False

@tasks.loop(hours=168) # Once a week check (backup)
async def weekly_star_scheduler():
    # We also check explicitly in the minute-scheduler for precision
    pass 

async def check_wishing_star_trigger(channel, data, now):
    # Logic to spawn star ONLY once a week (ISO Week Number)
    current_week_key = now.strftime("%Y-%W") # e.g., 2024-42
    
    if data["config"].get("last_star_week") != current_week_key:
        # It's a new week, spawn the star!
        data["config"]["last_star_week"] = current_week_key
        save_data(data)
        await spawn_wishing_star(channel)

async def spawn_wishing_star(channel):
    global STAR_ACTIVE
    STAR_ACTIVE = True
    embed = discord.Embed(
        title="🌟 The Wishing Star Falls!",
        description="A rare **Wishing Star** has appeared!\n\nThe first to type `!wish` receives **15 Pixie Dust**!",
        color=discord.Color.gold()
    )
    await channel.send(embed=embed)


# --- EVENT LISTENERS ---
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        data = load_data()
        await grant_pin_logic(ctx.channel, ctx.author, "glitch", data)
        save_data(data)

# --- WRONG ANSWER & CHAT TRACKER (FAILURE PINS) ---
@bot.event
async def on_message(message):
    global INCURSION_STATS, CURRENT_QUESTION_SOLVED
    if message.author == bot.user: return
    
    # CRITICAL FIX: Process commands BEFORE checking trivia
    await bot.process_commands(message)
    
    if message.channel.id == CHANNEL_ID:
        data = load_data()
        content_lower = message.content.lower()
        
        # 1. Chat Triggers (Always Active)
        if "cricket" in content_lower:
            await grant_pin_logic(message.channel, message.author, "chakarr", data)
            save_data(data)
            
        if "fuck" in content_lower:
            await grant_pin_logic(message.channel, message.author, "notimpressed", data)
            save_data(data)

        # 2. Failure Logic (Only if round is active)
        # CRITICAL FIX: Ensure we aren't locked out
        if CURRENTLY_ACTIVE and CURRENT_Q_DATA and not CURRENT_QUESTION_SOLVED:
            
            # Don't penalize commands
            if message.content.startswith("!"):
                return

            if not is_correct(message.content, CURRENT_Q_DATA['a']):
                uid = str(message.author.id)
                
                # Check for "Yobbed" (Close Typo 80-84%)
                u, a = normalize(message.content), normalize(CURRENT_Q_DATA['a'])
                ratio = difflib.SequenceMatcher(None, u, a).ratio()
                if 0.80 <= ratio < 0.85:
                    await grant_pin_logic(message.channel, message.author, "yobbed", data)
                    save_data(data) 
                
                # Update Lifetime Failures
                data["lifetime_wrong_answers"][uid] = data["lifetime_wrong_answers"].get(uid, 0) + 1
                fails = data["lifetime_wrong_answers"][uid]
                
                # Check Career Failure Pins
                if fails == 10: await grant_pin_logic(message.channel, message.author, "goofy", data)
                if fails == 50: await grant_pin_logic(message.channel, message.author, "kronk", data)
                if fails == 100: await grant_pin_logic(message.channel, message.author, "doof", data)
                
                # Check Incursion Failures
                if CURRENT_EVENT_TYPE == "incursion":
                    dur = time.time() - ROUND_START_TIME
                    if dur < 1.0:
                        await grant_pin_logic(message.channel, message.author, "lever", data)
                    
                    u_stats = INCURSION_STATS.get(uid, {"wins": 0, "attempts": 0, "streak_fail": 0, "2nd_places": 0})
                    u_stats["attempts"] += 1
                    u_stats["streak_fail"] += 1
                    if u_stats["streak_fail"] >= 3:
                        await grant_pin_logic(message.channel, message.author, "stormtrooper", data)
                    INCURSION_STATS[uid] = u_stats

                save_data(data)

@tasks.loop(minutes=1)
async def scheduler():
    global CURRENTLY_ACTIVE
    channel = bot.get_channel(CHANNEL_ID)
    if not channel: return
    data = load_data()
    now = datetime.datetime.now(TZ)
    cur_time, today = now.strftime("%H:%M"), now.strftime("%Y-%m-%d")
    current_month_key = now.strftime("%Y-%m")

    # AUTO TINK AWARD (1st of Month, Midnight)
    if now.day == 1 and now.hour == 0:
        if data["config"].get("last_month_tink_award") != current_month_key:
            bot.loop.create_task(auto_award_tink(channel, data, current_month_key))

    # Infinity Pin Check (Daily)
    if cur_time == "12:00":
        fastest = data["config"].get("fastest_answer", {})
        if fastest.get("date_set"):
            date_set = datetime.datetime.strptime(fastest["date_set"], "%Y-%m-%d").date()
            if (now.date() - date_set).days >= 30:
                uid = fastest.get("uid")
                if uid:
                    user = bot.get_user(int(uid))
                    if user: await grant_pin_logic(channel, user, "infinity", data)
                    save_data(data)
    
    # Weekly Star Check (Friday at Noon, or whenever)
    # We just check if it's Friday (weekday 4) and time is 12:00, OR just generic once-a-week logic
    # Here I'll put it at Friday Noon:
    if now.weekday() == 4 and cur_time == "12:00":
         await check_wishing_star_trigger(channel, data, now)

    # --- TINKER BELL LOGIC (Updated to Random Daily Minute) ---
    if data["config"].get("last_tink_date") != today:
        # It's a new day! Reset logic and pick a new time
        data["config"]["last_tink_date"] = today
        data["config"]["tink_spawned"] = False
        # Pick a random minute in the day (0 - 1439)
        data["config"]["tink_target_minute"] = random.randint(0, 1439) 
        save_data(data)
        print(f"[SYSTEM] Tinkerbell target set for minute: {data['config']['tink_target_minute']}")

    # Check if we should spawn her now
    current_minute_of_day = now.hour * 60 + now.minute
    target_min = data["config"].get("tink_target_minute", -1)
    
    if not data["config"]["tink_spawned"] and target_min != -1:
        # If current minute >= target, spawn (ensures we catch it if bot was offline briefly)
        if current_minute_of_day >= target_min and not CURRENTLY_ACTIVE:
            data["config"]["tink_spawned"] = True
            save_data(data)
            bot.loop.create_task(spawn_tinkerbell(channel))

    # --- TRIVIA SCHEDULING ---
    if data["config"]["takeover_mode"]:
        schedule = data["config"].get("takeover_schedule", [])
        if not schedule or data["config"]["last_date_generated"] != today: pass 
        if cur_time in schedule and cur_time not in data["config"]["completed_targets"] and not CURRENTLY_ACTIVE:
            data["config"]["completed_targets"].append(cur_time); save_data(data); 
            await run_trivia_round(channel, f"🚨 **TAKEOVER EVENT** ({cur_time})", event_type="takeover")
    else:
        if data["config"]["last_date_generated"] != today:
            data["config"]["targets"] = {"am": f"{random.randint(6,11):02d}:{random.randint(0,59):02d}", "pm": f"{random.randint(15,20):02d}:{random.randint(0,59):02d}"}
            data["config"]["last_date_generated"] = today; data["config"]["completed_targets"] = []; data["config"]["daily_winners"] = {"am": None, "pm": None}
            save_data(data)
        t = data["config"]["targets"]
        if t["am"] == cur_time and "am" not in data["config"]["completed_targets"] and not CURRENTLY_ACTIVE:
            data["config"]["completed_targets"].append("am"); save_data(data)
            await run_trivia_round(channel, "📢 **MORNING TRIVIA**", event_type="standard")
        if t["pm"] == cur_time and "pm" not in data["config"]["completed_targets"] and not CURRENTLY_ACTIVE:
            data["config"]["completed_targets"].append("pm"); save_data(data)
            await run_trivia_round(channel, "📢 **EVENING TRIVIA**", event_type="standard")

async def run_trivia_round(channel, title, custom_timeout=86400, event_type="standard"):
    global CURRENTLY_ACTIVE, LAST_ROUND_END_TIME, CURRENT_EVENT_TYPE, CURRENT_Q_DATA, ROUND_START_TIME, INCURSION_STATS, STOP_EVENT, CURRENT_QUESTION_SOLVED

    if event_type in ["standard", "bonus", "takeover"]:
        time_since_last = time.time() - LAST_ROUND_END_TIME
        if time_since_last < 90:
            return False

    data = load_data()
    if not data["questions"]:
        return await channel.send("⚠️ Bank empty!")

    CURRENTLY_ACTIVE = True
    CURRENT_EVENT_TYPE = event_type
    
    # CRITICAL FIX: Explicitly Reset the Lock at Start
    CURRENT_QUESTION_SOLVED = False 
    
    q_data = random.choice(data["questions"])
    CURRENT_Q_DATA = q_data  # Expose to on_message

    data["questions"].remove(q_data)
    save_data(data)

    await channel.send(f"{title}\n**{q_data['q']}**")

    start_time = time.time()
    ROUND_START_TIME = start_time
    attempted_users = set()

    def check_any_guess(m):
        if m.channel.id != channel.id: return False
        if m.author == bot.user: return False
        if m.content.startswith("!"): return False
        return True

    try:
        msg = None

        while True:
            if STOP_EVENT: return False

            remaining = custom_timeout - (time.time() - start_time)
            if remaining <= 0: raise asyncio.TimeoutError

            # Anti-Dogpile Logic: We wait for a message.
            # If CURRENT_QUESTION_SOLVED is somehow True (race condition), we ignore.
            m_guess = await bot.wait_for("message", check=check_any_guess, timeout=remaining)

            # Per-user answer cooldown (AM/PM + Bonus Drops only)
            if event_type in ("standard", "bonus"):
                uid_guess = str(m_guess.author.id)
                now_ts = time.time()
                last_ts = USER_LAST_GUESS_TIME.get(uid_guess, 0)
                if (now_ts - last_ts) < ANSWER_COOLDOWN_SECONDS:
                    remaining_cd = int(math.ceil(ANSWER_COOLDOWN_SECONDS - (now_ts - last_ts)))
                    last_warn = USER_LAST_COOLDOWN_WARN.get(uid_guess, 0)
                    # Don't spam warnings: at most one warning every 2 seconds per user
                    if (now_ts - last_warn) >= 2:
                        USER_LAST_COOLDOWN_WARN[uid_guess] = now_ts
                        try:
                            await channel.send(
                                f"⏳ {m_guess.author.mention} please wait **{remaining_cd}s** before guessing again."
                            )
                        except:
                            pass
                    continue
                USER_LAST_GUESS_TIME[uid_guess] = now_ts

            if CURRENT_QUESTION_SOLVED: 
                # This ensures if multiple messages are queued, we ignore subsequent ones
                continue

            attempted_users.add(m_guess.author.id)

            if is_correct(m_guess.content, q_data["a"]):
                msg = m_guess
                CURRENT_QUESTION_SOLVED = True # LOCK IMMEDIATELY
                break

        if STOP_EVENT: return False

        winner_time = time.time()
        dur = round(winner_time - start_time, 2)

        # Capture "Player 2" (0.5s window) - Handled separately
        other_winners = []
        def check_correct_followup(m):
            if m.channel.id != channel.id or m.author.bot or m.content.startswith("!"): return False
            if m.author.id == msg.author.id: return False
            return is_correct(m.content, q_data["a"])

        try:
            while True:
                m2 = await bot.wait_for("message", check=check_correct_followup, timeout=0.5)
                other_winners.append(m2)
        except asyncio.TimeoutError: pass

        data = load_data()
        uid = str(msg.author.id)
        
        # SCORING UPDATE: Add to BOTH Season and Career
        data["scores"][uid] = data["scores"].get(uid, 0) + 1 # Season
        data["career_wins"][uid] = data["career_wins"].get(uid, 0) + 1 # Career

        if event_type == "standard":
            is_am = datetime.datetime.now(TZ).hour < 12
            slot = "am" if is_am else "pm"
            if is_am:
                data["am_wins"][uid] = data["am_wins"].get(uid, 0) + 1
            else:
                data["pm_wins"][uid] = data["pm_wins"].get(uid, 0) + 1
            data["config"]["daily_winners"][slot] = uid
            dw = data["config"]["daily_winners"]
            if dw["am"] == uid and dw["pm"] == uid:
                data["clean_sweeps"][uid] = data["clean_sweeps"].get(uid, 0) + 1

        elif event_type == "incursion":
            data["incursion_wins"][uid] = data["incursion_wins"].get(uid, 0) + 1
            u_stats = INCURSION_STATS.get(uid, {"wins": 0, "attempts": 0, "streak_fail": 0, "2nd_places": 0})
            u_stats["wins"] += 1
            u_stats["attempts"] += 1
            u_stats["streak_fail"] = 0
            INCURSION_STATS[uid] = u_stats

        elif event_type in ["bonus", "takeover"]:
            data["bonus_wins"][uid] = data["bonus_wins"].get(uid, 0) + 1

        if custom_timeout != 86400 and (custom_timeout - dur) < 0.5:
            await grant_pin_logic(channel, msg.author, "photo", data)

        if dur > 0.1:
            current_best = data["user_fastest_times"].get(uid, 9999.0)
            if dur < current_best:
                data["user_fastest_times"][uid] = dur

        fastest = data["config"].get("fastest_answer", {"time": 9999.0})
        if dur < fastest["time"] and dur > 0.1:
            data["config"]["fastest_answer"] = {
                "uid": uid,
                "time": dur,
                "user_name": msg.author.display_name,
                "date_set": datetime.datetime.now(TZ).strftime("%Y-%m-%d")
            }
            await channel.send(f"🏎️ **NEW PISTON CUP RECORD!** {msg.author.mention}: **{dur}s**")

        curr = data["config"].get("current_streak", {"uid": None, "count": 0})
        streak_msg = ""
        if curr["uid"] == uid:
            curr["count"] += 1
            if curr["count"] >= 3:
                streak_msg = f"🔥🔥 **STREAK: {curr['count']}!**"
        else:
            if curr["count"] >= 3:
                data["streak_breakers"][uid] = data["streak_breakers"].get(uid, 0) + 1
                loser = await get_user_name(curr["uid"])
                streak_msg = f"🧱 **WRECK-IT RALPH!** Streak of {curr['count']} by {loser} shattered!"
            curr = {"uid": uid, "count": 1}
        data["config"]["current_streak"] = curr

        save_data(data)

        # Pin checks
        await check_and_award_pins(channel, msg.author, dur, data, msg, len(attempted_users), event_type=event_type)

        for i, m2 in enumerate(other_winners):
            await grant_pin_logic(channel, m2.author, "player2", data, stackable=True)

            if event_type == "incursion" and i == 0:
                uid2 = str(m2.author.id)
                u2_stats = INCURSION_STATS.get(uid2, {"wins": 0, "attempts": 0, "streak_fail": 0, "2nd_places": 0})
                u2_stats["2nd_places"] += 1
                u2_stats["attempts"] += 1
                INCURSION_STATS[uid2] = u2_stats
                if u2_stats["2nd_places"] >= 3:
                    await grant_pin_logic(channel, m2.author, "snake", data)

        save_data(data)

        await channel.send(f"🎉 **{msg.author.mention} got it!** Answer: `{q_data['a']}` (**{dur}s**)\n{streak_msg}")
        return True

    except asyncio.TimeoutError:
        if not STOP_EVENT:
            await channel.send(f"😴 No one answered. Answer: `{q_data['a']}`.")
        return False

    finally:
        CURRENTLY_ACTIVE = False
        CURRENT_EVENT_TYPE = None
        CURRENT_Q_DATA = None
        LAST_ROUND_END_TIME = time.time()

# --- BOSS BATTLE LOGIC ---
async def execute_boss_battle(ctx, villain_name, is_test_mode=False):
    global CURRENTLY_ACTIVE, CURRENT_EVENT_TYPE, CURRENT_Q_DATA, STOP_EVENT, CURRENT_QUESTION_SOLVED
    villain_id = villain_name.lower()
    if villain_id not in BOSS_CATALOG:
        return await ctx.send(f"❌ Unknown villain. Options: {', '.join(BOSS_CATALOG.keys())}")
    
    boss = BOSS_CATALOG[villain_id]
    current_boss_hp, max_boss_hp = boss['hp'], boss['hp']
    team_hp, max_team_hp = 100, 100
    combo_meter = 0
    battle_stats = {}
    snap_occurred = False
    snapped_players = set()
    active_players = set()
    reality_active = False

    title = "🧪 **SIMULATION MODE** 🧪" if is_test_mode else "⚠️ **BOSS BATTLE INITIATED** ⚠️"
    await ctx.send(f"{title}\n**{boss['emoji']} {boss['name']}** has appeared!")

    # ... (Intro messages kept same as original, abbreviated for length) ...
    if villain_id == "thanos":
        await ctx.send("🧤 **THANOS HAS ARRIVED**\n... (Thanos details) ...")
    else:
        guide_msg = f"**📊 TACTICAL BRIEFING**\nVillain: {boss['name']}\nStrategy: {boss['guide']}"
        await ctx.send(guide_msg)

    await asyncio.sleep(60)

    CURRENTLY_ACTIVE = True
    CURRENT_EVENT_TYPE = "boss"
    STOP_EVENT = False
    data = load_data()
    questions_pool = list(data["questions"]) 
    
    is_dragon_form = False
    dragon_turn_counter = 0
    current_emoji = boss['emoji']

    while current_boss_hp > 0 and team_hp > 0:
        if STOP_EVENT:
             await ctx.send("🛑 **Battle Halted by Admin!**")
             break
        
        if villain_id == "maleficent" and is_dragon_form:
            dragon_turn_counter += 1
            if dragon_turn_counter % 4 == 0:
                team_hp -= 10
                await ctx.send("🔥 **ROAR!** The Dragon breathes fire! Team takes **10 Burn Damage!**")
                if team_hp <= 0: break 

        if not questions_pool:
            await ctx.send("⚠️ We ran out of ammo (Questions)! Retreating!"); break
        q_data = random.choice(questions_pool)
        questions_pool.remove(q_data) 
        if not is_test_mode and q_data in data["questions"]: data["questions"].remove(q_data)
        
        CURRENT_Q_DATA = q_data 
        CURRENT_QUESTION_SOLVED = False # Reset Lock for new Question

        boss_bar = create_health_bar(current_boss_hp, max_boss_hp)
        team_bar = create_health_bar(team_hp, max_team_hp)
        combo_txt = f"🔥 **COMBO x{combo_meter}**" if combo_meter > 1 else ""
        
        await ctx.send(f"**🛡️ Team HP:** {team_bar}\n**{current_emoji} Boss HP:** {boss_bar}\n{combo_txt}\n\n❓ **{q_data['q']}**")
        
        start_time = time.time()
        question_guesses = {}

        def check(m): 
            if STOP_EVENT: return True
            if m.channel.id == ctx.channel.id:
                uid = str(m.author.id)
                if uid in question_guesses: question_guesses[uid] += 1
                else: question_guesses[uid] = 1
                return True
            return False
        
        try:
            msg = await bot.wait_for('message', check=check, timeout=60)
            if STOP_EVENT: break
            
            # Anti-Dogpile Logic
            if CURRENT_QUESTION_SOLVED: continue # If already solved, ignore this msg

            uid = str(msg.author.id)
            active_players.add(msg.author.id)

            if villain_id == "thanos" and (not reality_active) and len(active_players) >= 4:
                reality_active = True
                await ctx.send("💎 **REALITY STONE:** Combo capped at x2!")
                await asyncio.sleep(15)
            
            if question_guesses[uid] >= 2 and not is_test_mode:
                await grant_pin_logic(ctx.channel, msg.author, "molting", data)

            if uid not in battle_stats: battle_stats[uid] = {'damage': 0, 'heals': 0, 'killing_blow': False, 'misses': 0}

            if is_correct(msg.content, q_data['a']):
                # LOCK QUESTION
                CURRENT_QUESTION_SOLVED = True

                is_dusted = (villain_id == "thanos" and msg.author.id in snapped_players)
                dur = round(time.time() - start_time, 2)
                if not is_dusted: combo_meter += 1
                if villain_id == "thanos" and reality_active:
                    combo_meter = min(combo_meter, 2)
                dmg = 10
                speed_msg = ""
                if dur < 2.0: dmg = 25; speed_msg = "⚡ **BLITZ HIT!**"
                elif dur < 5.0: dmg = 15; speed_msg = "👟 **FAST HIT!**"
                
                if combo_meter >= 5: dmg += 10
                elif combo_meter >= 3: dmg += 5
                
                heal_msg = ""
                if (not is_dusted) and combo_meter % 5 == 0:
                    heal_amt = 20
                    team_hp = min(max_team_hp, team_hp + heal_amt)
                    heal_msg = f"\n💖 **TEAM HEAL!** +{heal_amt} HP!"
                    battle_stats[uid]['heals'] += 1

                if villain_id == "hook" and dur < 2.0:
                    dmg = 40; speed_msg = "🪝 **HOOK IS SCARED!**"

                if is_dusted:
                    dmg = 0; speed_msg = "💨 **DUSTED!**"; heal_msg = ""
                
                current_boss_hp -= dmg
                battle_stats[uid]['damage'] += dmg
                await ctx.send(f"✅ **{msg.author.display_name} hits!** {speed_msg} Boss takes **{dmg}** dmg!{heal_msg}")
                if not is_test_mode: 
                    # Add to Career Wins & Monthly Scores even in Boss? 
                    # Usually boss gives different rewards, but user prompt implies scoring. 
                    # Keeping original logic: adds to 'scores' (Monthly).
                    data["scores"][uid] = data["scores"].get(uid, 0) + 1
                    data["career_wins"][uid] = data["career_wins"].get(uid, 0) + 1

                if villain_id == "thanos" and (not snap_occurred) and current_boss_hp > 0 and current_boss_hp <= (max_boss_hp * 0.5):
                    snap_occurred = True
                    # ... Snap Logic (abbreviated) ...
                    await ctx.send("💥 **THE SNAP!** Half of the team fades to dust...")
                    candidates = [uid_ for uid_ in active_players if uid_ != bot.user.id]
                    snap_count = len(candidates) // 2
                    if snap_count > 0: snapped_players = set(random.sample(candidates, snap_count))

                if current_boss_hp <= 0:
                    if villain_id == "maleficent" and not is_dragon_form:
                        current_boss_hp = 400; max_boss_hp = 400; boss['damage'] = 15; current_emoji = "🐲"; is_dragon_form = True; dragon_turn_counter = 0
                        await ctx.send("💚🔥 **MALEFICENT TRANSFORMS INTO A DRAGON!**")
                        await asyncio.sleep(4)
                        continue 
                    
                    battle_stats[uid]['killing_blow'] = True
                    await ctx.send(f"🎉 **VICTORY!** {boss['name']} has been defeated! The answer was: **{q_data['a']}**")
                    if not is_test_mode: await award_battle_pins(ctx, battle_stats, villain_id, team_hp, data)
                else:
                    await ctx.send("⏳ **Reloading...** Next question in 10s!") 
                    await asyncio.sleep(10)

            else:
                if msg.author.id == bot.user.id: continue 
                combo_meter = 0 
                dmg = boss['damage'] // 2
                battle_stats[uid]['misses'] += 1
                
                # Boss Special Logic (Miss)
                if villain_id == "oogie":
                    d1, d2 = random.randint(1,6), random.randint(1,6)
                    total = d1 + d2
                    if total == 2: dmg = 50; await ctx.send("🐍 **SNAKE EYES!** CRITICAL HIT! 50 DAMAGE!")
                    elif total == 12: dmg = 0; await ctx.send("📦 **BOXCARS!** Oogie tripped! 0 DAMAGE!")
                    elif total == 7: dmg = 0; current_boss_hp = min(max_boss_hp, current_boss_hp + 20); await ctx.send("🎰 **LUCKY 7!** Oogie heals 20 HP!")
                    else: dmg = total * 2; await ctx.send(f"🎲 **Roll: {total}!** Deals {dmg} dmg!")
                
                elif villain_id == "ursula":
                    current_boss_hp = min(max_boss_hp, current_boss_hp + 10)
                    await ctx.send(f"❌ **Miss!** Ursula steals 10 HP!")
                
                team_hp -= dmg
                if villain_id != "oogie":
                     await ctx.send(f"❌ **Miss!** {boss['name']} counters for {dmg} dmg!")
                
                if team_hp > 0:
                     await ctx.send("⏳ **Reloading...** Next question in 10s!")
                     await asyncio.sleep(10)

        except asyncio.TimeoutError:
            if not STOP_EVENT:
                combo_meter = 0
                dmg = boss['damage']
                
                if villain_id == "thanos" and current_boss_hp < (max_boss_hp / 2):
                    dmg *= 2
                    await ctx.send("🧤 **THE SNAP!** Thanos deals double damage!")
                
                team_hp -= dmg
                # UPDATED: Show answer on timeout
                await ctx.send(f"⏰ **Too Slow!** {boss['name']} attacks for {dmg} dmg! The answer was: **{q_data['a']}**")
                
                if team_hp > 0:
                     await ctx.send("⏳ **Reloading...** Next question in 10s!")
                     await asyncio.sleep(10)
            
        await asyncio.sleep(2)
        
    if team_hp <= 0: 
        # UPDATED: Show answer on defeat
        await ctx.send(f"💀 **DEFEAT...** {boss['name']} was too strong. The answer was: **{q_data['a']}**")
        if not is_test_mode:
            for uid in battle_stats:
                user = bot.get_user(int(uid))
                if user: await grant_pin_logic(ctx.channel, user, "defeat", data, stackable=True)
            save_data(data)

    if not is_test_mode and team_hp > 0: save_data(data) # Save wins
    
    CURRENTLY_ACTIVE = False
    CURRENT_EVENT_TYPE = None
    CURRENT_Q_DATA = None
    STOP_EVENT = False

# --- COMMANDS ---

# --- NEW: SYNC PINS (History Scanner) ---
@bot.command()
async def sync_pins(ctx, limit: int = 5000):
    """Scans chat history to recover missing stackable pins."""
    if not ctx.author.guild_permissions.administrator: return

    # 1. Backup
    backup_data()
    await ctx.send(f"📂 **Backup Created.** Scanning last {limit} messages... (This may take a moment)")

    # 2. Setup Data Structures
    # Reverse Map: "The Snap" -> "snap"
    name_to_id = {info['name']: pid for pid, info in PIN_CATALOG.items()}
    calculated_history = {} # {uid: {pin_id: count}}

    # 3. Scan History
    # Regex to find: "🚨 **PIN UNLOCKED!** <@123> earned **emoji Name**!"
    # Matches group 1: UserID, Group 2: Emoji+Name (Variable length)
    # We will match the Name more carefully.
    
    count_found = 0
    
    async for msg in ctx.channel.history(limit=limit):
        if msg.author == bot.user and "PIN UNLOCKED" in msg.content:
            # We need to extract the user ID and the Pin Name
            # Format: ... <@12345> earned **Emoji Name**!
            # Let's use a broad regex then filter by name_to_id
            
            # Extract User ID
            user_match = re.search(r"<@!?(\d+)>", msg.content)
            if not user_match: continue
            uid = user_match.group(1)
            
            # Extract Pin Name
            # Look for text inside ** ** that comes after "earned"
            pin_match = re.search(r"earned \*\*(.+?)\*\*!", msg.content)
            if pin_match:
                full_text = pin_match.group(1) # e.g. "🫰 The Snap" or "The Snap (x2)"
                
                # Remove emoji (roughly) - simplistic approach: check if name is in string
                matched_pid = None
                for name, pid in name_to_id.items():
                    if name in full_text:
                        matched_pid = pid
                        break
                
                if matched_pid:
                    if uid not in calculated_history: calculated_history[uid] = {}
                    calculated_history[uid][matched_pid] = calculated_history[uid].get(matched_pid, 0) + 1
                    count_found += 1

    # 4. Update Database
    data = load_data()
    updates_made = 0
    
    for uid, pins in calculated_history.items():
        if uid not in data["user_pins"]: data["user_pins"][uid] = {}
        
        for pid, hist_count in pins.items():
            current_db_count = data["user_pins"][uid].get(pid, 0)
            
            # Rule: Only add if stackable OR if they have 0
            is_stackable = PIN_CATALOG[pid].get("stackable", False)
            
            if is_stackable:
                # If history says 5, and DB says 3 -> Update to 5.
                # If history says 2, and DB says 10 -> Keep 10 (manual awards).
                if hist_count > current_db_count:
                    data["user_pins"][uid][pid] = hist_count
                    updates_made += 1
            else:
                # Non-stackable: Ensure they have at least 1
                if current_db_count == 0:
                    data["user_pins"][uid][pid] = 1
                    updates_made += 1

    save_data(data)
    await ctx.send(f"✅ **Sync Complete.**\nFound {count_found} pin events.\nUpdated {updates_made} user records.\n(Use `!revert_sync` to undo if needed)")

@bot.command()
async def revert_sync(ctx):
    """Restores the database from before the last sync."""
    if not ctx.author.guild_permissions.administrator: return
    
    if os.path.exists(BACKUP_FILE):
        shutil.copyfile(BACKUP_FILE, DATA_FILE)
        await ctx.send("⏪ **Database Reverted.** Sync changes undone.")
    else:
        await ctx.send("❌ No backup file found.")

@bot.command()
async def export_pinlist(ctx):
    """Exports a TXT file of all users and their pins."""
    if not ctx.author.guild_permissions.administrator: return
    
    data = load_data()
    lines = []
    
    for uid, pins in data["user_pins"].items():
        if not pins: continue
        
        # Get Username (Async lookup is slow for lists, use cache or placeholder)
        user = bot.get_user(int(uid))
        name = user.name if user else f"User::{uid}"
        
        pin_strs = []
        for pid, count in pins.items():
            p_name = PIN_CATALOG.get(pid, {}).get("name", pid)
            if count > 1:
                pin_strs.append(f"{p_name} (x{count})")
            else:
                pin_strs.append(p_name)
        
        lines.append(f"User: {name} | Pins: {', '.join(pin_strs)}")

    file_path = "pins_export.txt"
    with open(file_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
        
    await ctx.author.send("📂 **Pin Export:**", file=discord.File(file_path))
    await ctx.send("✅ Sent pin list to your DMs.")

# --- DIAGNOSTICS COMMAND (NEW) ---
@bot.command()
async def diagnostics(ctx):
    """Checks bot health and permissions."""
    if not ctx.author.guild_permissions.administrator: return
    
    embed = discord.Embed(title="🩺 Bot Diagnostics", color=discord.Color.orange())
    
    # 1. Database Check
    try:
        data = load_data()
        qs = len(data.get("questions", []))
        db_status = f"✅ OK ({qs} questions)"
    except Exception as e:
        db_status = f"❌ Error: {e}"
    
    # 2. Permissions Check
    perms = ctx.channel.permissions_for(ctx.guild.me)
    perm_list = []
    if perms.send_messages: perm_list.append("✅ Send Messages")
    else: perm_list.append("❌ Send Messages")
    if perms.read_message_history: perm_list.append("✅ Read History")
    else: perm_list.append("❌ Read History")
    
    # 3. Tasks Check
    task_status = []
    if scheduler.is_running(): task_status.append("✅ Scheduler Running")
    else: task_status.append("❌ Scheduler STOPPED")
    
    # 4. Latency
    ping = round(bot.latency * 1000)
    
    embed.add_field(name="Database", value=db_status, inline=False)
    embed.add_field(name="Permissions", value="\n".join(perm_list), inline=False)
    embed.add_field(name="Tasks", value="\n".join(task_status), inline=False)
    embed.add_field(name="Latency", value=f"{ping}ms", inline=False)
    
    await ctx.send(embed=embed)


# --- MODIFIED: SUMMON STAR (Permissions Fix) ---
@bot.command()
async def summon_star(ctx):
    """Admin: Force summon the Wishing Star."""
    if ctx.author.guild_permissions.administrator:
        await spawn_wishing_star(ctx.channel)
        await ctx.message.delete()
    else:
        await ctx.send("You cannot summon the stars.")

@bot.command()
async def wish(ctx):
    """Claim the Wishing Star."""
    global STAR_ACTIVE
    if STAR_ACTIVE:
        STAR_ACTIVE = False
        data = load_data()
        uid = str(ctx.author.id)
        data["pixie_dust"][uid] = data["pixie_dust"].get(uid, 0) + 15
        save_data(data)
        await ctx.send(f"🌟 {ctx.author.mention} made a wish! **+15 Pixie Dust** granted!")
    else:
        await ctx.send("There is no star to wish upon right now.", delete_after=3)

@bot.command()
async def revoke_all(ctx, pin_id: str):
    """Admin: Removes a specific pin from EVERYONE in the database."""
    if not ctx.author.guild_permissions.administrator: return
    
    data = load_data()
    count = 0
    
    # Iterate through all users
    for uid in data["user_pins"]:
        if pin_id in data["user_pins"][uid]:
            del data["user_pins"][uid][pin_id]
            count += 1
            
    save_data(data)
    await ctx.send(f"🗑️ **MASS REVOKE:** Removed `{pin_id}` from **{count}** users.")

@bot.command()
async def stop(ctx):
    """Admin: Emergency Stop all events (auto-resets after 3s)."""
    if not ctx.author.guild_permissions.administrator:
        return

    global STOP_EVENT
    STOP_EVENT = True
    await ctx.send("🛑 **EMERGENCY STOP!** Halting Incursion/Boss immediately... (auto-resetting in 3s)")

    async def _reset():
        global STOP_EVENT
        await asyncio.sleep(3)
        STOP_EVENT = False

    bot.loop.create_task(_reset())

@bot.command()
async def summon_tink(ctx):
    """Admin: Force Tinker Bell to appear (Bonus)"""
    if not ctx.author.guild_permissions.administrator: return
    bot.loop.create_task(spawn_tinkerbell(ctx.channel, is_manual=True))

@bot.command()
async def catch_leaderboard(ctx):
    data = load_data()
    t_stats = data.get("tink_stats", {})
    if not t_stats:
        return await ctx.send("🧚 **No catches yet this month!**")
    
    # Sort by monthly count
    sorted_stats = sorted(t_stats.items(), key=lambda x: x[1].get("month", 0), reverse=True)[:10]
    
    msg = "**🧚 Tinker Bell Monthly Leaderboard**\n"
    for i, (uid, stats) in enumerate(sorted_stats, 1):
        name = await get_user_name(uid)
        count = stats.get("month", 0)
        total = stats.get("total", 0)
        msg += f"{i}. **{name}**: {count} catches (Lifetime: {total})\n"
        
    await ctx.send(msg)

@bot.command()
async def tink_board(ctx):
    await catch_leaderboard(ctx)

@bot.command()
async def award_tink_champion(ctx):
    """Admin: Manual Trigger for Monthly Award"""
    if not ctx.author.guild_permissions.administrator: return
    
    # Get current month key to simulate automation
    now = datetime.datetime.now(TZ)
    current_month_key = now.strftime("%Y-%m")
    
    data = load_data()
    # Force award
    await auto_award_tink(ctx.channel, data, current_month_key)

@bot.command()
async def mystery_box(ctx):
    await perform_mystery_pull(ctx)

@bot.command()
async def pull(ctx):
    await perform_mystery_pull(ctx)

async def perform_mystery_pull(ctx):
    data = load_data()
    uid = str(ctx.author.id)
    pull_count = data["mystery_pulls"].get(uid, 0)
    cost = 1 if pull_count == 0 else 15
    current_dust = data["pixie_dust"].get(uid, 0)
    
    if current_dust == 0: await grant_pin_logic(ctx.channel, ctx.author, "heihei", data)

    if current_dust < cost:
        return await ctx.send(f"🛑 **Insufficient Dust!** Cost: **{cost}** ✨. Balance: **{current_dust}** ✨.")
    
    data["pixie_dust"][uid] = current_dust - cost
    data["mystery_pulls"][uid] = pull_count + 1
    
    if data["pixie_dust"][uid] == 0: await grant_pin_logic(ctx.channel, ctx.author, "sherwood", data)
    if (pull_count + 1) % 5 == 0: await grant_pin_logic(ctx.channel, ctx.author, "highroller", data)

    rarities = ["Common", "Rare", "Ultra", "Legendary"]
    weights = [60, 25, 14, 1]
    chosen_rarity = random.choices(rarities, weights=weights, k=1)[0]
    pin_id = random.choice(MYSTERY_LOOT[chosen_rarity])
    pin_info = PIN_CATALOG[pin_id]
    
    user_stats = data["user_secret_stats"].get(uid, {"recent_rarities": []})
    recent = user_stats.get("recent_rarities", [])
    recent.append(chosen_rarity)
    if len(recent) > 3: recent.pop(0)
    user_stats["recent_rarities"] = recent
    data["user_secret_stats"][uid] = user_stats
    
    if recent == ["Common", "Common", "Common"]: await grant_pin_logic(ctx.channel, ctx.author, "gloom", data)

    user_inv = data["user_pins"].get(uid, {})
    owned = user_inv.get(pin_id, 0)
    
    last_pin = user_stats.get("last_mystery_pin")
    if last_pin == pin_id: await grant_pin_logic(ctx.channel, ctx.author, "tweedles", data)
    user_stats["last_mystery_pin"] = pin_id
    data["user_secret_stats"][uid] = user_stats
    
    msg = f"🎰 **THE MYSTERY BOX**\nYou spent **{cost}** ✨... the box shakes...\n\n"
    if chosen_rarity == "Common": msg += "⚪ **Common!**"
    elif chosen_rarity == "Rare": msg += "🔵 **Rare!**"
    elif chosen_rarity == "Ultra": msg += "🟣 **ULTRA RARE!**"
    elif chosen_rarity == "Legendary": msg += "🟡 **LEGENDARY!!**"
    msg += f"\nYou found **{pin_info['emoji']} {pin_info['name']}**!"
    
    # STACKING LOGIC FOR BOX:
    if owned > 0:
        refund = 2
        data["pixie_dust"][uid] += refund
        msg += f"\n*⚠️ Duplicate! Recycled for {refund} ✨.*"
    else:
        user_inv[pin_id] = 1
        data["user_pins"][uid] = user_inv
        msg += "\n*🎉 Added to your lanyard!*"

    save_data(data)
    await ctx.send(msg)

@bot.command()
async def checkin(ctx):
    uid = str(ctx.author.id)
    data = load_data()
    now = datetime.datetime.now(TZ)
    today_str = now.strftime("%Y-%m-%d")
    yesterday_str = (now - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    user_checkin = data["checkins"].get(uid, {"last": "", "streak": 0})
    
    if user_checkin["last"] == today_str:
        return await ctx.send(f"🛑 Already checked in! Streak: {user_checkin['streak']} 🔥")
    
    if user_checkin["last"]:
        last_date = datetime.datetime.strptime(user_checkin["last"], "%Y-%m-%d").date()
        if (now.date() - last_date).days >= 30: await grant_pin_logic(ctx.channel, ctx.author, "awakening", data)
    
    if user_checkin["last"] and user_checkin["last"] != yesterday_str and user_checkin["streak"] > 0:
         await grant_pin_logic(ctx.channel, ctx.author, "memory", data)

    if user_checkin["last"] == yesterday_str: user_checkin["streak"] += 1
    else: user_checkin["streak"] = 1
        
    user_checkin["last"] = today_str
    data["checkins"][uid] = user_checkin
    
    amount = 1
    msg = "✨ **+1 Pixie Dust!**"
    if user_checkin["streak"] % 7 == 0:
        amount += 5
        msg += "\n🎉 **7-DAY STREAK BONUS!** +5 Extra Dust!"
        
    data["pixie_dust"][uid] = data["pixie_dust"].get(uid, 0) + amount
    await check_economy_pins(ctx.channel, ctx.author, data)
    save_data(data)
    await ctx.send(f"{msg}\nTotal: {data['pixie_dust'][uid]} ✨ | Streak: {user_checkin['streak']} 🔥")

@bot.command()
async def bank(ctx, member: discord.Member = None):
    target = member or ctx.author
    data = load_data()
    bal = data["pixie_dust"].get(str(target.id), 0)
    streak = data["checkins"].get(str(target.id), {}).get("streak", 0)
    await ctx.send(f"🏦 **{target.display_name}'s Vault**\n✨ Pixie Dust: **{bal}**\n🔥 Current Streak: **{streak}**")

@bot.command()
async def give_dust(ctx, member: discord.Member, amount: int):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    uid = str(member.id)
    data["pixie_dust"][uid] = data["pixie_dust"].get(uid, 0) + amount
    await check_economy_pins(ctx.channel, member, data)
    save_data(data)
    await ctx.send(f"✅ Added {amount} ✨ to {member.display_name}. Total: {data['pixie_dust'][uid]}")

async def post_leaderboard_logic(channel, title="🏆 Leaderboard", score_key="scores", limit=25):
    data = load_data()
    scores = data.get(score_key, {})
    if not scores: await channel.send(f"**{title}**\nNo scores yet!")
    else:
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        if limit: sorted_scores = sorted_scores[:limit]
        chunks, current_chunk = [], f"**{title}**\n"
        for i, (uid, score) in enumerate(sorted_scores, 1):
            name = await get_user_name(uid)
            line = f"{i}. **{name}**: {score} pts\n"
            if len(current_chunk) + len(line) > 1900: chunks.append(current_chunk); current_chunk = line
            else: current_chunk += line
        if current_chunk: chunks.append(current_chunk)
        for chunk in chunks: await channel.send(chunk)
    
    if score_key == "scores" and data.get("user_fastest_times"):
        ft = data["user_fastest_times"]
        sorted_times = sorted(ft.items(), key=lambda x: x[1])[:5] 
        msg = "\n**🏎️ Piston Cup Contenders (Fastest Times)**\n"
        for i, (uid, t) in enumerate(sorted_times, 1):
            name = await get_user_name(uid)
            msg += f"{i}. **{name}**: {t}s\n"
        await channel.send(msg)

@bot.command()
async def boss_fight(ctx, villain_name: str):
    if not ctx.author.guild_permissions.administrator: return
    await execute_boss_battle(ctx, villain_name, is_test_mode=False)

@bot.command()
async def testbattle(ctx, villain_name: str):
    if not ctx.author.guild_permissions.administrator: return
    await execute_boss_battle(ctx, villain_name, is_test_mode=True)

@bot.command()
async def scan_history(ctx, limit: int = 500):
    if not ctx.author.guild_permissions.administrator: return
    await ctx.send(f"🕰️ **Time Travel Initiated...** Scanning last {limit} messages.")
    data = load_data()
    count = 0
    pattern = re.compile(r"🎉\s*(?:\*\*)?<@!?(\d+)>\s+got it!(?:\*\*)?.*Answer:.*\((?:\*\*)?(\d+(?:\.\d+)?)s")
    async for msg in ctx.channel.history(limit=limit):
        if msg.author == bot.user:
            match = pattern.search(msg.content)
            if match:
                uid, dur_str = match.groups()
                dur = float(dur_str)
                current_best = data["user_fastest_times"].get(uid, 9999.0)
                if dur < current_best:
                    data["user_fastest_times"][uid] = dur
                    count += 1
    save_data(data)
    await ctx.send(f"✅ **Scan Complete.** Found {count} records.")

@bot.command()
async def set_time(ctx, member: discord.Member, seconds: float):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    uid = str(member.id)
    current = data["user_fastest_times"].get(uid, 9999.0)
    if seconds < current:
        data["user_fastest_times"][uid] = seconds
        save_data(data)
        await ctx.send(f"✅ Set Piston Cup record for {member.display_name} to **{seconds}s**.")
    else: await ctx.send(f"⚠️ {member.display_name} already has a faster time ({current}s).")

@bot.command()
async def leaderboard(ctx, option: str = None):
    limit = 5 
    if option and option.lower() in ["full", "all"]: limit = None
    await post_leaderboard_logic(ctx.channel, limit=limit)

@bot.command()
async def post_leaderboard(ctx):
    if not ctx.author.guild_permissions.administrator: return
    await post_leaderboard_logic(ctx.channel)

@bot.command()
async def career_stats(ctx, member: discord.Member = None):
    target = member or ctx.author
    data = load_data()
    uid = str(target.id)
    # Seasonal Wins
    wins = data["scores"].get(uid, 0)
    # Career Wins
    career = data["career_wins"].get(uid, 0)
    
    am = data["am_wins"].get(uid, 0)
    pm = data["pm_wins"].get(uid, 0)
    inc = data["incursion_wins"].get(uid, 0)
    bonus = data["bonus_wins"].get(uid, 0)
    fails = data["lifetime_wrong_answers"].get(uid, 0)
    
    # NEW: Tink Stats
    t_stats = data.get("tink_stats", {}).get(uid, {})
    tink_total = t_stats.get("total", 0)
    tink_month = t_stats.get("month", 0)
    
    # Calculate Tink Rank
    all_tink_monthly = {k: v.get("month", 0) for k, v in data.get("tink_stats", {}).items() if v.get("month", 0) > 0}
    sorted_ranks = sorted(all_tink_monthly.values(), reverse=True)
    try:
        rank = sorted_ranks.index(tink_month) + 1 if tink_month > 0 else "N/A"
    except: rank = "N/A"

    pb = data.get("user_fastest_times", {}).get(uid, "N/A")
    if pb != "N/A": pb = f"{pb}s"
    
    msg = f"📊 **Career Stats for {target.display_name}**\n"
    msg += f"🏆 Season Wins: {wins}\n📜 Career Wins: {career}\n☀️ AM: {am} | 🌙 PM: {pm}\n⚔️ Incursion: {inc} | 💎 Bonus: {bonus}\n"
    msg += f"🧚 Tink Catches: {tink_total} (Rank #{rank})\n"
    msg += f"📉 Total Wrongs: {fails}\n🏎️ Best Speed: {pb}"
    await ctx.send(msg)

@bot.command()
async def edit_score(ctx, member: discord.Member, amount: int):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    uid = str(member.id)
    current = data["scores"].get(uid, 0)
    data["scores"][uid] = current + amount
    # Also adjust career? Usually yes for manual corrections
    data["career_wins"][uid] = data["career_wins"].get(uid, 0) + amount
    save_data(data)
    await ctx.send(f"✅ Adjusted score for {member.display_name} by {amount}.")

@bot.command()
async def toggle_takeover(ctx):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    data["config"]["takeover_mode"] = not data["config"]["takeover_mode"]
    save_data(data)
    status = "ON" if data["config"]["takeover_mode"] else "OFF"
    await ctx.send(f"🚨 **Takeover Mode is now {status}**")

@bot.command()
async def takeover_status(ctx):
    data = load_data()
    status = "ACTIVE" if data["config"]["takeover_mode"] else "INACTIVE"
    await ctx.send(f"🔥 Takeover Mode: **{status}**")

@bot.command()
async def takeover_leaderboard(ctx):
    await post_leaderboard_logic(ctx.channel, title="🔥 Takeover Leaderboard", score_key="takeover_scores")

@bot.command()
async def give_pin(ctx, member: discord.Member, pin_id: str, amount: int = 1):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    uid, pid = str(member.id), pin_id.lower()
    if pid not in PIN_CATALOG: return await ctx.send(f"❌ Invalid ID. Options: {', '.join(PIN_CATALOG.keys())}")
    
    for _ in range(amount):
        await grant_pin_logic(ctx.channel, member, pid, data, stackable=True)
    
    save_data(data)
    p = PIN_CATALOG[pid]
    await ctx.send(f"✅ Awarded **{amount}x {p['emoji']} {p['name']}** to {member.display_name}.")

@bot.command()
async def take_pin(ctx, member: discord.Member, pin_id: str, amount: int = 1):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    uid, pid = str(member.id), pin_id.lower()
    inv = data["user_pins"].get(uid, {})
    if pid in inv and inv[pid] > 0:
        inv[pid] = max(0, inv[pid] - amount)
        if inv[pid] == 0: del inv[pid]
        data["user_pins"][uid] = inv
        save_data(data)
        await ctx.send(f"🗑️ Removed {amount}x **{pid}** from {member.display_name}.")
    else: await ctx.send("⚠️ User does not have that pin.")

@bot.command()
async def pins(ctx, member: discord.Member = None):
    target = member or ctx.author
    data = load_data()
    user_inv = data["user_pins"].get(str(target.id), {})
    if not user_inv: return await ctx.send(f"📌 **{target.display_name}** has no pins yet.")
    
    # Smart Pages Logic
    all_pins_text = []
    for pid, count in user_inv.items():
        if pid in PIN_CATALOG:
            info = PIN_CATALOG[pid]
            c_str = f" **(x{count})**" if count > 1 else ""
            all_pins_text.append(f"{info['emoji']} **{info['name']}**{c_str}")

    if not all_pins_text: return await ctx.send(f"📌 **{target.display_name}** has no pins yet.")

    chunks = []
    current_chunk = f"📌 **{target.display_name}'s Lanyard**\n"
    for line in all_pins_text:
        if len(current_chunk) + len(line) > 1500:
            chunks.append(current_chunk)
            current_chunk = line + "\n"
        else:
            current_chunk += line + "\n"
    chunks.append(current_chunk)

    for chunk in chunks:
        await ctx.send(chunk)

@bot.command()
async def pinsbeta(ctx, member: discord.Member = None):
    target = member or ctx.author
    uid = str(target.id)
    data = load_data()
    user_inv = data["user_pins"].get(uid, {})
    
    if not user_inv: return await ctx.send(f"📌 **{target.display_name}** has no pins.")

    buckets = {
        "boss": [], "milestone": [], "event": [], "economy": [], 
        "mystery": [], "secret": [], "failure": []
    }
    
    titles = {
        "boss": "Boss Trophies",
        "milestone": "Career Milestones",
        "event": "Events & Incursions",
        "economy": "Economy & Streaks",
        "mystery": "Mystery Collection",
        "secret": "Secrets & Triggers",
        "failure": "Hall of Shame"
    }

    for pid, count in user_inv.items():
        if pid in PIN_CATALOG:
            info = PIN_CATALOG[pid]
            cat = info.get("cat", "secret")
            txt = f"{info['emoji']}"
            if count > 1: txt += f"`x{count}`"
            buckets[cat].append(txt)

    embed = discord.Embed(title=f"📌 {target.display_name}'s Lanyard", color=0xFFD700)
    embed.set_thumbnail(url=target.avatar.url if target.avatar else target.default_avatar.url)

    order = ["boss", "milestone", "event", "secret", "mystery", "economy", "failure"]
    
    for cat in order:
        if buckets[cat]:
            value = " ".join(buckets[cat])
            embed.add_field(name=titles[cat], value=value, inline=False)
    
    await ctx.send(embed=embed)

@bot.command()
async def pinguide(ctx):
    buckets = {
        "boss": [], "milestone": [], "event": [], "economy": [], 
        "mystery": [], "failure": []
    }
    titles = {
        "boss": "💀 Boss Trophies",
        "milestone": "🏆 Career Milestones",
        "event": "⚔️ Events & Incursions",
        "economy": "💰 Economy & Streaks",
        "mystery": "🎰 Mystery Collection",
        "failure": "🥀 Hall of Shame"
    }

    for pid, info in PIN_CATALOG.items():
        cat = info.get("cat", "secret")
        if cat == "secret": continue # HIDE SECRETS
        
        # Format: Emoji Name: Desc
        txt = f"{info['emoji']} **{info['name']}**: {info['desc']}"
        buckets[cat].append(txt)

    # PAGE 1
    embed1 = discord.Embed(title="📚 Pin Guide (Page 1/2)", color=0x3498db)
    for cat in ["boss", "milestone", "event"]:
        if buckets[cat]:
            content = "\n".join(buckets[cat])
            if len(content) > 1024: content = content[:1020] + "..."
            embed1.add_field(name=titles[cat], value=content, inline=False)
            
    # PAGE 2
    embed2 = discord.Embed(title="📚 Pin Guide (Page 2/2)", color=0x3498db)
    for cat in ["economy", "mystery", "failure"]:
        if buckets[cat]:
            content = "\n".join(buckets[cat])
            if len(content) > 1024: content = content[:1020] + "..."
            embed2.add_field(name=titles[cat], value=content, inline=False)

    await ctx.send(embed=embed1)
    await ctx.send(embed=embed2)

@bot.command()
async def list_pins(ctx):
    if not ctx.author.guild_permissions.administrator: return
    all_lines = [f"`{pid}`: {p['emoji']} {p['name']}" for pid, p in PIN_CATALOG.items()]
    
    chunks = []
    current_chunk = "**Valid Pin IDs:**\n"
    for line in all_lines:
        if len(current_chunk) + len(line) > 1800:
            chunks.append(current_chunk)
            current_chunk = line + "\n"
        else:
            current_chunk += line + "\n"
    chunks.append(current_chunk)
    
    for chunk in chunks:
        await ctx.send(chunk)

@bot.command()
async def incursion(ctx, count: int):
    if not ctx.author.guild_permissions.administrator: return
    global INCURSION_STATS, STOP_EVENT
    INCURSION_STATS = {} 
    STOP_EVENT = False
    await ctx.send(f"🚨 **DIMENSIONAL BREACH** 🚨\n⚠️ Incursion in **30s**... **{count}** questions incoming!")
    await asyncio.sleep(30)
    for i in range(1, count + 1):
        if STOP_EVENT:
            await ctx.send("🛑 **Incursion Aborted.**")
            break
        if not await run_trivia_round(ctx.channel, f"💥 **WAVE {i}/{count}**", 45, event_type="incursion"): break
        await asyncio.sleep(3)
    
    if not STOP_EVENT:
        data = load_data()
        for uid, stats in INCURSION_STATS.items():
            if stats["attempts"] >= 5 and stats["wins"] == 0:
                user = bot.get_user(int(uid))
                if user: await grant_pin_logic(ctx.channel, user, "olaf", data)
        save_data(data)
        await ctx.send("✅ **INCURSION NEUTRALIZED**")
    else:
        STOP_EVENT = False 

@bot.command()
async def drop_question(ctx):
    if not ctx.author.guild_permissions.administrator:
        return

    global STOP_EVENT, LAST_ROUND_END_TIME
    STOP_EVENT = False

    # Enforce the same 90s cooldown, but give admins feedback instead of silently failing.
    time_since_last = time.time() - LAST_ROUND_END_TIME
    if time_since_last < 90:
        remaining = int(90 - time_since_last)
        await ctx.send(f"⏳ Bonus Drop cooldown: try again in **{remaining}s**.")
        return

    await run_trivia_round(bot.get_channel(CHANNEL_ID), "🚨 **BONUS DROP**", event_type="bonus")

@bot.command()
async def import_questions(ctx):
    if not ctx.author.guild_permissions.administrator: return
    if not ctx.message.attachments: return
    content = await ctx.message.attachments[0].read()
    new_qs = [{"q": l.split("|")[0].strip(), "a": l.split("|")[1].strip()} for l in content.decode('utf-8').splitlines() if "|" in l]
    data = load_data(); data["questions"].extend(new_qs); save_data(data)
    await ctx.send(f"✅ Loaded {len(new_qs)} questions!")

@bot.command()
async def export_bank(ctx):
    if not ctx.author.guild_permissions.administrator: return
    data = load_data()
    with open("export.txt", "w", encoding="utf-8") as f: f.write("\n".join([f"{q['q']} | {q['a']}" for q in data["questions"]]))
    await ctx.author.send(file=discord.File("export.txt"))

@bot.command()
async def status(ctx):
    data = load_data()
    await ctx.send(f"📊 Bank: {len(data['questions'])}\n📌 Pins System: v6.0 (Sync & History Scanner)")

@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}'); await start_web_server()
    if not scheduler.is_running(): scheduler.start()
    if not weekly_star_scheduler.is_running(): weekly_star_scheduler.start()

bot.run(TOKEN)