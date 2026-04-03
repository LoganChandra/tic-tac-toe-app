
import os
import sys
import spotipy
from spotipy.oauth2 import SpotifyOAuth

# --- Virtual Environment Activation (for agent's exec calls) ---
# This block ensures the virtual environment is active when the script is run
# through exec, even if the parent shell doesn't have it activated.
# Assumes venv-spotify is in the parent directory of spotify_controller/
script_dir = os.path.dirname(os.path.abspath(__file__))
venv_path = os.path.join(script_dir, '..', 'venv-spotify')
activate_script = os.path.join(venv_path, 'bin', 'activate_this.py')

if os.path.exists(activate_script):
    try:
        with open(activate_script) as f:
            exec(f.read(), {'__file__': activate_script})
        # Add site-packages to sys.path if not already present
        python_version_path = f'python{sys.version_info.major}.{sys.version_info.minor}'
        site_packages_path = os.path.join(venv_path, 'lib', python_version_path, 'site-packages')
        if site_packages_path not in sys.path:
            sys.path.insert(0, site_packages_path)
        # print(f"Virtual environment activated: {venv_path}") # For debugging
    except Exception as e:
        print(f"Error activating virtual environment: {e}", file=sys.stderr)
else:
    print(f"Warning: Virtual environment activation script not found at {activate_script}", file=sys.stderr)

# --- Configuration ---
# Client ID and Secret should ideally come from OpenClaw's environment variables
# For reliability in exec calls, we provide fallbacks directly in the script.
CLIENT_ID = os.environ.get('SPOTIPY_CLIENT_ID', 'e46d8786df114c9ebecbf8c793049e01')
CLIENT_SECRET = os.environ.get('SPOTIPY_CLIENT_SECRET', '3dc19b601b264aec9806b96ef9eb3a9c')

SPOTIPY_REDIRECT_URI = 'http://127.0.0.1:8888/callback'

SCOPES = [
    'user-read-playback-state',
    'user-modify-playback-state',
    'user-read-currently-playing',
    'user-library-read',
    'user-library-modify',
]

# Path to store the token cache. This should be relative to the workspace.
CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.cache-spotify-controller')

def get_spotify_instance():
    \"\"\"Authenticates with Spotify and returns a Spotipy client instance.\"\"\"
    if not CLIENT_ID or not CLIENT_SECRET:
        print("Error: Spotify Client ID and/or Client Secret are not set.", file=sys.stderr)
        return None

    sp_oauth = SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=SPOTIPY_REDIRECT_URI,
        scope=SCOPES,
        cache_path=CACHE_PATH,
        open_browser=False
    )

    token_info = None
    if os.path.exists(CACHE_PATH):
        try:
            token_info = sp_oauth.get_access_token(as_dict=False)
        except Exception as e:
            print(f"Error refreshing token from cache: {e}. Token might be invalid or expired.", file=sys.stderr)

    if not token_info:
        print("Error: Failed to get Spotify access token. Cached token invalid or expired. Manual re-authorization might be needed.", file=sys.stderr)
        return None

    return spotipy.Spotify(auth=token_info)

def play_pause_toggle():
    \"\"\"Toggles play/pause for the current playback.\"\"\"
    sp = get_spotify_instance()
    if not sp: return

    current_playback = sp.current_playback()

    if current_playback and current_playback['is_playing']:
        print("Pausing Spotify...")
        sp.pause_playback()
    else:
        print("Playing Spotify...")
        sp.start_playback()

def skip_track():
    \"\"\"Skips to the next track.\"\"\"\
    sp = get_spotify_instance()
    if not sp: return

    print("Skipping to next track...")
    sp.next_track()

def previous_track():
    \"\"\"Goes to the previous track.\"\"\"\
    sp = get_spotify_instance()
    if not sp: return

    print("Going to previous track...")
    sp.previous_track()

def set_volume(volume_percent):
    \"\"\"Sets the playback volume.\"\"\"\
    if not (0 <= volume_percent <= 100):
        print("Volume must be between 0 and 100.", file=sys.stderr)
        return
    sp = get_spotify_instance()
    if not sp: return

    print(f"Setting volume to {volume_percent}%...")
    sp.volume(volume_percent)

def currently_playing():
    \"\"\"Gets information about the currently playing track.\"\"\"\
    sp = get_spotify_instance()
    if not sp: return

    current_playback = sp.current_playback()
    if current_playback and current_playback['is_playing']:
        item = current_playback['item']
        artist_names = ", ".join([artist['name'] for artist in item['artists']])
        print(f"Currently playing: {item['name']} by {artist_names} (Album: {item['album']['name']})")
    elif current_playback:
        print("Spotify is paused.")
    else:
        print("Nothing is currently playing on Spotify.")
        # Attempt to activate device if nothing is playing but a device is available
        devices = sp.devices()
        if devices and devices['devices']:
            active_device = next((d for d in devices['devices'] if d['is_active']), None)
            if not active_device:
                # Pick the first available device and try to transfer playback
                first_device_id = devices['devices'][0]['id']
                print(f"No active device, attempting to transfer playback to {devices['devices'][0]['name']} ({first_device_id})", file=sys.stderr)
                try:
                    sp.transfer_playback(device_id=first_device_id, force_play=False)
                    print(f"Playback transferred to {devices['devices'][0]['name']}. Please try playing music again.")
                except Exception as e:
                    print(f"Failed to transfer playback: {e}", file=sys.stderr)


def play_track_by_name(track_name):
    \"\"\"Searches for a track by name and plays it on the active device.\"\"\"\
    sp = get_spotify_instance()
    if not sp: return

    print(f"Searching for '{track_name}'...")
    results = sp.search(q=track_name, type='track', limit=1)
    tracks = results['tracks']['items']

    if not tracks:
        print(f"No track found for '{track_name}'.", file=sys.stderr)
        return

    track = tracks[0]
    artist_names = ", ".join([artist['name'] for artist in track['artists']])
    print(f"Found: {track['name']} by {artist_names}. Attempting to play...")

    try:
        # Check for an active device first
        current_playback = sp.current_playback()
        active_device_id = None
        if current_playback and current_playback['device']:
            active_device_id = current_playback['device']['id']
        else:
            devices_response = sp.devices()
            if devices_response and devices_response['devices']:
                # Find an active device or the first available one
                active_device = next((d for d in devices_response['devices'] if d['is_active']), None)
                if not active_device:
                    active_device = devices_response['devices'][0] # Fallback to first available
                active_device_id = active_device['id']
                print(f"No active playback detected. Attempting to play on device: {active_device['name']}", file=sys.stderr)
                sp.transfer_playback(device_id=active_device_id, force_play=False) # Transfer to make it active

        if active_device_id:
            sp.start_playback(device_id=active_device_id, uris=[track['uri']])
            print(f"Started playing '{track['name']}'.")
        else:
            print("No Spotify device found or active. Please ensure Spotify is running on a device.", file=sys.stderr)


    except spotipy.exceptions.SpotifyException as e:
        if e.http_status == 404:
            print("No active device found or playback context is invalid. Please start Spotify on a device first.", file=sys.stderr)
        else:
            print(f"Error playing track: {e}", file=sys.stderr)
    except Exception as e:
        print(f"An unexpected error occurred while playing track: {e}", file=sys.stderr)


# --- Main execution block (for direct script calls) ---
if __name__ == "__main__":
    print("Spotify Controller Initialized.")
    print("Available functions:")
    print("  - play_pause_toggle()")
    print("  - skip_track()")
    print("  - previous_track()")
    print("  - set_volume(volume_percent)")
    print("  - currently_playing()")
    print("  - play_track_by_name(track_name)")
    print("\\nTo use, call these functions after setting environment variables.")
    print("Example: python -c 'from spotify_controller.main import play_pause_toggle; play_pause_toggle()'")
