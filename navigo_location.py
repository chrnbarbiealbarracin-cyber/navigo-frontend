"""Permission-based browser location for the Navigo Streamlit student pilot.

Uses Streamlit V2 components (not an iframe). Only requests GPS when a student
presses the button. Rounds coordinates to 3 decimals (~100 m) before sending
any location to the Streamlit server. No location is saved to disk.
"""
import math
import streamlit as st

# These are existing TGOS-reviewed hospital building-address coordinates used
# ONLY as optional approximate reference points, not as the user's actual GPS.
KAOHSIUNG_AREAS = {
    'gushan': ('Gushan · near Municipal United Hospital', '鼓山區 · 市立聯合醫院附近', 22.654924, 120.291698),
    'sanmin': ('Sanmin · near KMU Hospital', '三民區 · 高醫附近', 22.645178, 120.310001),
    'qianjin': ('Qianjin · near Municipal Ta-Tung Hospital', '前金區 · 市立大同醫院附近', 22.626989, 120.297205),
    'niaosong': ('Niaosong · near Chang Gung Hospital', '鳥松區 · 高雄長庚附近', 22.649847, 120.356029),
    'xiaogang': ('Xiaogang · near Municipal Siaogang Hospital', '小港區 · 市立小港醫院附近', 22.567467, 120.363369),
    'yanchao': ('Yanchao · near E-DA Hospital', '燕巢區 · 義大醫院附近', 22.765521, 120.364451),
}


# Kaohsiung's 38 administrative districts. The coordinate for each district is
# ONE existing TGOS-QA-accepted building-address reference point closest to the
# median accepted address coordinate in that district (not a polygon centroid,
# not the student's GPS position, and NOT proof of a facility entrance).
# derived from Navigo_Facilities_2947_Coordinate_Staging.csv.
# Tuple: (English UI label, Traditional Chinese label, lat, lon, QA point count).
KAOHSIUNG_DISTRICTS = {
    '阿蓮區': ('Alian District', '阿蓮區', 22.879666, 120.329697, 16),
    '大寮區': ('Daliao District', '大寮區', 22.612359, 120.390662, 54),
    '大社區': ('Dashe District', '大社區', 22.731691, 120.348568, 20),
    '大樹區': ('Dashu District', '大樹區', 22.690048, 120.431004, 20),
    '鳳山區': ('Fengshan District', '鳳山區', 22.625567, 120.35099, 348),
    '岡山區': ('Gangshan District', '岡山區', 22.792943, 120.296398, 100),
    '鼓山區': ('Gushan District', '鼓山區', 22.660857, 120.292124, 161),
    '湖內區': ('Hunei District', '湖內區', 22.907162, 120.222751, 14),
    '甲仙區': ('Jiaxian District', '甲仙區', 23.083935, 120.587453, 2),
    '苓雅區': ('Lingya District', '苓雅區', 22.622906, 120.320169, 251),
    '林園區': ('Linyuan District', '林園區', 22.505862, 120.393418, 31),
    '六龜區': ('Liugui District', '六龜區', 22.995615, 120.636416, 6),
    '路竹區': ('Luzhu District', '路竹區', 22.862718, 120.261514, 38),
    '茂林區': ('Maolin District', '茂林區', 22.88641, 120.664111, 1),
    '美濃區': ('Meinong District', '美濃區', 22.895215, 120.541286, 15),
    '彌陀區': ('Mituo District', '彌陀區', 22.781354, 120.249267, 9),
    '那瑪夏區': ('Namasia District', '那瑪夏區', 23.246904, 120.702305, 1),
    '楠梓區': ('Nanzi District', '楠梓區', 22.72363, 120.297783, 153),
    '內門區': ('Neimen District', '內門區', 22.923372, 120.454553, 3),
    '鳥松區': ('Niaosong District', '鳥松區', 22.660329, 120.361116, 11),
    '前金區': ('Qianjin District', '前金區', 22.628926, 120.296336, 59),
    '前鎮區': ('Qianzhen District', '前鎮區', 22.607869, 120.317587, 174),
    '橋頭區': ('Qiaotou District', '橋頭區', 22.753717, 120.307143, 27),
    '茄萣區': ('Qieding District', '茄萣區', 22.898803, 120.184723, 17),
    '旗津區': ('Qijin District', '旗津區', 22.598161, 120.280224, 8),
    '旗山區': ('Qishan District', '旗山區', 22.88389, 120.483215, 46),
    '仁武區': ('Renwu District', '仁武區', 22.68109, 120.351106, 80),
    '三民區': ('Sanmin District', '三民區', 22.645648, 120.320707, 445),
    '杉林區': ('Shanlin District', '杉林區', 22.975584, 120.542312, 3),
    '桃源區': ('Taoyuan District', '桃源區', 23.158453, 120.764176, 1),
    '田寮區': ('Tianliao District', '田寮區', 22.873011, 120.359378, 1),
    '小港區': ('Xiaogang District', '小港區', 22.568515, 120.355107, 83),
    '新興區': ('Xinxing District', '新興區', 22.630796, 120.30721, 131),
    '燕巢區': ('Yanchao District', '燕巢區', 22.79303, 120.361659, 15),
    '鹽埕區': ('Yancheng District', '鹽埕區', 22.626427, 120.28452, 17),
    '永安區': ('Yongan District', '永安區', 22.818441, 120.225436, 5),
    '梓官區': ('Ziguan District', '梓官區', 22.746535, 120.261589, 19),
    '左營區': ('Zuoying District', '左營區', 22.675533, 120.307597, 312),
}

GPS_BUTTON = st.components.v2.component(
    'navigo_browser_gps',
    html="""<div class="navigo-geolocation">
      <div class="navigo-geolocation-actions">
        <button type="button" data-action="locate"><svg class="navigo-nearby-pin" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="#DAF1F0" stroke="#178B95" stroke-width="2"><path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></svg><span></span></button>
        <button type="button" data-action="clear"></button>
      </div>
      <div class="navigo-geolocation-status" role="status" aria-live="polite"></div>
    </div>""",
    css="""
      .navigo-geolocation { font-family: var(--st-font, sans-serif); }
      .navigo-geolocation-actions { display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; }
      .navigo-geolocation button { border-radius: .5rem; padding:.55rem .85rem;
        font:inherit; font-weight:650; cursor:pointer; border:1px solid #0b838d; }
      .navigo-geolocation button[data-action="locate"] { display:inline-flex;align-items:center;gap:.4rem;background:#e6f5f2;color:#115e59; }
      .navigo-geolocation button[data-action="clear"] { background:white; color:#185471; border-color:#cee0e8; }
      .navigo-geolocation button:disabled { opacity:.6; cursor:wait; }
      .navigo-geolocation button:focus-visible { outline:3px solid #f4ac36; outline-offset:3px; }
      .navigo-geolocation-status { margin-top:.4rem; min-height:1rem;
        font-size:.8rem; color:var(--st-text-color, #31465c); }
    """,
    js="""
      export default function(component) {
        const { parentElement, data, setStateValue } = component;
        const locate = parentElement.querySelector('[data-action="locate"]');
        const clear = parentElement.querySelector('[data-action="clear"]');
        const status = parentElement.querySelector('.navigo-geolocation-status');
        locate.querySelector('span').textContent = data.locateLabel;
        clear.textContent = data.clearLabel;
        locate.onclick = () => {
          // This callback runs only after explicit student interaction.
          if (!navigator.geolocation) {
            setStateValue('gps', {error: 'unsupported', at: Date.now()});
            return;
          }
          locate.disabled = true;
          status.textContent = data.loadingLabel;
          navigator.geolocation.getCurrentPosition(
            (position) => {
              locate.disabled = false;
              status.textContent = '';
              // ~100 m grid; do not send raw high-precision GPS coordinates.
              setStateValue('gps', {
                latitude: Math.round(position.coords.latitude * 1000) / 1000,
                longitude: Math.round(position.coords.longitude * 1000) / 1000,
                accuracy_m: Math.round(position.coords.accuracy),
                at: Date.now()
              });
            },
            (err) => {
              locate.disabled = false;
              status.textContent = '';
              setStateValue('gps', {
                error: err.code === 1 ? 'denied' : err.code === 3 ? 'timeout' : 'unavailable',
                at: Date.now()
              });
            },
            { enableHighAccuracy: false, timeout: 12000, maximumAge: 60000 }
          );
        };
        clear.onclick = () => {
          status.textContent = '';
          setStateValue('gps', null);
        };
      }
    """,
)


def browser_gps(zh: bool = False):
    """Return component state, or None if the student has not pressed Locate."""
    result = GPS_BUTTON(
        key='navigo_browser_gps_control',
        data={
            'locateLabel': '使用目前位置' if zh else 'Use my current location',
            'clearLabel': '清除位置' if zh else 'Clear location',
            'loadingLabel': '正在確認位置…' if zh else 'Requesting browser location…',
        },
    )
    return getattr(result, 'gps', None)


def valid_origin(latitude, longitude):
    """Validate finite, Earth-range coordinates; round to ~100m before API use."""
    try:
        lat, lon = float(latitude), float(longitude)
        if not (math.isfinite(lat) and math.isfinite(lon)):
            return {}
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return {'origin_latitude': round(lat, 3), 'origin_longitude': round(lon, 3)}
    except (ValueError, TypeError):
        pass
    return {}


def gps_origin(gps):
    if not isinstance(gps, dict) or gps.get('error'):
        return {}
    accuracy = gps.get('accuracy_m')
    try:
        # Do not rank by a very low-quality position fix.
        if accuracy is not None and (not math.isfinite(float(accuracy)) or float(accuracy) > 1500):
            return {}
    except (TypeError, ValueError):
        return {}
    return valid_origin(gps.get('latitude'), gps.get('longitude'))
