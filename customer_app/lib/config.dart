// The publishable key is designed to ship inside apps.
const supabaseUrl = 'https://aedvzuhfpifdqdnjzmrf.supabase.co';
const supabaseKey = 'sb_publishable_y266ewYEBSi53U-Vzm4JlA_9xLAbNt2';
// Default reaches your PC over USB (adb reverse). Hosted builds pass --dart-define=API_URL=https://...
const apiUrl = String.fromEnvironment('API_URL', defaultValue: 'http://127.0.0.1:8001');

// Google Cloud "Web application" OAuth client ID (public, not the secret).
const googleWebClientId = String.fromEnvironment('GOOGLE_WEB_CLIENT_ID', defaultValue: '');
