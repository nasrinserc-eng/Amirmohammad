import os
import logging
from dotenv import load_dotenv

import telegram
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters

import spotipy
from spotipy.oauth2 import SpotifyClientCredentials

import yt_dlp

# Load environment variables from .env file for local development
load_dotenv()

# --- Configuration ---
# Get credentials from environment variables
TELEGRAM_TOKEN = os.getenv("8360202192:AAGpiGWfXJnLcLGvhHtgtTN6uh-DaVeHE5c")
SPOTIPY_CLIENT_ID = os.getenv("207032a06a9e468aa18882f45bc1b6b4")
SPOTIPY_CLIENT_SECRET = os.getenv("3303797598fb4990b1f0c8dd1b86aaa7")

# --- Logging Setup ---
# Essential for debugging, especially on a server
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- Spotify API Client ---
try:
    spotify = spotipy.Spotify(
        auth_manager=SpotifyClientCredentials(
            client_id=SPOTIPY_CLIENT_ID,
            client_secret=SPOTIPY_CLIENT_SECRET
        )
    )
except Exception as e:
    logger.error(f"Failed to initialize Spotify client: {e}")
    spotify = None

# --- Telegram Bot Handlers ---

def start(update, context):
    """Handler for the /start command."""
    user_name = update.effective_user.first_name
    welcome_message = (
        f"سلام {user_name}! 👋\n\n"
        "اسم آهنگ مورد نظرت رو برای من بفرست تا برات پیداش کنم و بفرستم.\n\n"
        "مثال: `Billie Eilish - bad guy`"
    )
    update.message.reply_text(welcome_message, parse_mode=telegram.ParseMode.MARKDOWN)

def help_command(update, context):
    """Handler for the /help command."""
    help_text = (
        "کافیه اسم آهنگ و خواننده رو تایپ کنی.\n\n"
        "هرچقدر دقیق‌تر بنویسی، منم آهنگ درست‌تری رو پیدا می‌کنم!"
    )
    update.message.reply_text(help_text)

def search_and_send_song(update, context):
    """The main function to search, download, and send the song."""
    chat_id = update.effective_chat.id
    query = update.message.text

    if not spotify:
        context.bot.send_message(chat_id, "❌  لطفاً بعداً تلاش کنید.")
        return

    # 1. Inform the user that the process has started
    status_message = context.bot.send_message(chat_id, "🔎 درحال جستجو... ")
    message_id = status_message.message_id

    # 2. Search on Spotify
    try:
        results = spotify.search(q=query, type='track', limit=1)
        if not results['tracks']['items']:
            context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text="😕 آهنگی با این مشخصات پیدا نشد. لطفاً اسم رو دقیق‌تر وارد کن."
            )
            return
        
        track = results['tracks']['items'][0]
        track_name = track['name']
        artist_name = ', '.join(artist['name'] for artist in track['artists'])
        album_art_url = track['album']['images'][0]['url'] if track['album']['images'] else None
        
        # Prepare a more precise query for YouTube
        youtube_query = f"{track_name} {artist_name}"
        
    except Exception as e:
        logger.error(f"Error searching Spotify: {e}")
        context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text="خطایی در ارتباط با اسپاتیفای رخ داد.")
        return

    # 3. Download from YouTube using yt-dlp
    context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text="📥 در حال دانلود آهنگ...")

    downloaded_file_path = None
    try:
        ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': f'{chat_id}_%(id)s.%(ext)s', # Unique name to avoid conflicts
            'noplaylist': True,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch:{youtube_query}", download=True)['entries'][0]
            # Figure out the final downloaded filename (after conversion to mp3)
            downloaded_file_path = f"{chat_id}_{info['id']}.mp3"

    except Exception as e:
        logger.error(f"Error downloading with yt-dlp: {e}")
        context.bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text="🚫 مشکلی در دانلود آهنگ پیش آمد. لطفاً دوباره تلاش کن."
        )
        return
    
    # 4. Send the audio file to the user
    context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text="🚀 در حال آپلود و ارسال...")

    try:
        with open(downloaded_file_path, 'rb') as audio_file:
            caption = f"🎵 {track_name}\n👤 {artist_name}"
            context.bot.send_audio(
                chat_id=chat_id,
                audio=audio_file,
                caption=caption,
                thumb=album_art_url,
                title=track_name,
                performer=artist_name,
                timeout=60  # Increase timeout for larger files
            )
        # Delete the status message after success
        context.bot.delete_message(chat_id=chat_id, message_id=message_id)

    except Exception as e:
        logger.error(f"Error sending audio: {e}")
        context.bot.edit_message_text(chat_id=chat_id, message_id=message_id, text="خطایی در ارسال فایل صوتی رخ داد.")

    finally:
        # 5. Clean up the downloaded file
        if downloaded_file_path and os.path.exists(downloaded_file_path):
            os.remove(downloaded_file_path)
            logger.info(f"Cleaned up file: {downloaded_file_path}")


def main():
    """Start the bot."""
    if not all([TELEGRAM_TOKEN, SPOTIPY_CLIENT_ID, SPOTIPY_CLIENT_SECRET]):
        logger.error("FATAL: One or more environment variables are not set.")
        return

    updater = Updater(TELEGRAM_TOKEN)
    dispatcher = updater.dispatcher

    # Add handlers
    dispatcher.add_handler(CommandHandler("start", start))
    dispatcher.add_handler(CommandHandler("help", help_command))
    # Handle all non-command text messages
    dispatcher.add_handler(MessageHandler(Filters.text & ~Filters.command, search_and_send_song))

    # Start the Bot
    updater.start_polling()
    logger.info("Bot has started successfully!")
    updater.idle()

if __name__ == '__main__':
    main()
