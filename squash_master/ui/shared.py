import json
from pathlib import Path
import pygame

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = PROJECT_ROOT / "settings.json"
DEFAULT_SETTINGS = {"language": "zh"}
_SETTINGS = dict(DEFAULT_SETTINGS)


def reload_settings():
    global _SETTINGS
    data = dict(DEFAULT_SETTINGS)
    try:
        if SETTINGS_PATH.exists():
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
    except Exception:
        pass
    if data.get("language") not in ("zh", "en"):
        data["language"] = "zh"
    _SETTINGS = data
    return dict(_SETTINGS)


def save_settings():
    try:
        SETTINGS_PATH.write_text(json.dumps(_SETTINGS, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def get_language():
    return _SETTINGS.get("language", "zh")


def set_language(language):
    if language in ("zh", "en"):
        _SETTINGS["language"] = language
        save_settings()


reload_settings()

STRINGS = {
    "zh": {
        "project":"壁球大师", "select_mode":"选择模式", "vs_ai":"人机对战",
        "vs_ai_sub":"战术 AI · 简单 / 俱乐部 / 高级", "solo":"单人练习",
        "solo_sub":"连续回合 · 击球练习 · 发球练习", "local_2p":"本地双人",
        "local_2p_sub":"同键盘对战 · 完整计分 · LET / STROKE", "settings":"设置",
        "quit":"退出", "language":"语言", "chinese":"中文", "english":"English",
        "back":"返回", "paused":"已暂停", "resume":"继续比赛", "main_menu":"返回主菜单",
        "pause_hint":"Esc / P 暂停", "menu_hint":"↑↓ / W S 选择 · Enter / 点击确认",
        "setting_hint":"选择游戏界面语言", "server":"发球方", "turn":"当前", "serve":"发球",
        "rally":"回合", "controls":"操作", "difficulty":"难度", "easy":"简单",
        "club":"俱乐部", "advanced":"高级", "solo_rally":"单人练习", "best":"最佳",
        "next_swing":"下一拍", "ready_to_hit":"可以击球", "ball_outgoing":"球正在飞向前墙",
        "bounces":"落地", "last_contact":"上次击球", "last_miss":"上次失误", "straight":"直线",
        "cross":"斜线", "boast":"侧墙球", "drop":"小球", "lob":"高吊", "volley":"截击",
        "forehand":"正手", "backhand":"反手", "show_controls":"H 操作",
        "p1_keys":"P1  WASD 移动 | F 直线 | Shift+F 斜线 | G 侧墙 | R 小球 | T 高吊 | V 截击",
        "p2_keys":"P2  方向键移动 | Enter 直线 | Shift+Enter 斜线 | J 侧墙 | K 小球 | L 高吊 | ; 截击",
        "ai_control":"AI 自动移动、回 T，并根据位置选择击球",
        "ai_keys":"1 简单 | 2 俱乐部 | 3 高级 | Space 发球 | Shift+Space 高吊发球",
        "shared_keys":"Space 发球 | Shift+Space 高吊发球 | H 隐藏操作",
        "solo_keys":"WASD 移动 | F 直线 | Shift+F 斜线 | G 侧墙 | R 小球 | T 高吊 | V 截击 | Space 发球 | Shift+Space 高吊发球 | Enter 喂球",
        "quality":"质量", "wall":"前墙高度", "pause_help":"↑↓ 选择 · Enter 确认 · Esc 返回"
    },
    "en": {
        "project":"Squash Master", "select_mode":"SELECT MODE", "vs_ai":"VS AI",
        "vs_ai_sub":"Tactical AI · Easy / Club / Advanced", "solo":"SOLO",
        "solo_sub":"Continuous rally · Shot practice · Serve practice", "local_2p":"LOCAL 2 PLAYER",
        "local_2p_sub":"Same keyboard · Full scoring · LET / STROKE", "settings":"SETTINGS",
        "quit":"QUIT", "language":"LANGUAGE", "chinese":"中文", "english":"English",
        "back":"BACK", "paused":"PAUSED", "resume":"RESUME", "main_menu":"MAIN MENU",
        "pause_hint":"Esc / P pause", "menu_hint":"↑↓ / W S select · Enter / click confirm",
        "setting_hint":"Choose the interface language", "server":"SERVER", "turn":"TURN", "serve":"SERVE",
        "rally":"RALLY", "controls":"CONTROLS", "difficulty":"DIFFICULTY", "easy":"EASY",
        "club":"CLUB", "advanced":"ADVANCED", "solo_rally":"SOLO RALLY", "best":"BEST",
        "next_swing":"NEXT SWING", "ready_to_hit":"READY TO HIT", "ball_outgoing":"BALL OUTGOING",
        "bounces":"BOUNCES", "last_contact":"LAST CONTACT", "last_miss":"LAST MISS", "straight":"STRAIGHT",
        "cross":"CROSS", "boast":"BOAST", "drop":"DROP", "lob":"LOB", "volley":"VOLLEY",
        "forehand":"FOREHAND", "backhand":"BACKHAND", "show_controls":"H controls",
        "p1_keys":"P1  WASD | F Straight | Shift+F Cross | G Boast | R Drop | T Lob | V Volley",
        "p2_keys":"P2  Arrows | Enter Straight | Shift+Enter Cross | J Boast | K Drop | L Lob | ; Volley",
        "ai_control":"AI moves automatically, recovers to the T, and chooses tactical shots",
        "ai_keys":"1 Easy | 2 Club | 3 Advanced | Space serve | Shift+Space lob serve",
        "shared_keys":"Space Serve | Shift+Space Lob Serve | H Hide Controls",
        "solo_keys":"WASD | F Straight | Shift+F Cross | G Boast | R Drop | T Lob | V Volley | Space Serve | Shift+Space Lob Serve | Enter Feed",
        "quality":"QUALITY", "wall":"WALL", "pause_help":"↑↓ select · Enter confirm · Esc back"
    }
}


def tr(key):
    lang = get_language()
    return STRINGS.get(lang, STRINGS["en"]).get(key, key)


def ui_font(size, bold=False):
    candidates = ["PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", "Arial Unicode MS", "Arial"]
    for name in candidates:
        try:
            path = pygame.font.match_font(name, bold=bold)
            if path:
                return pygame.font.Font(path, size)
        except Exception:
            pass
    return pygame.font.Font(None, size)


def localize_message(message):
    if get_language() != "zh" or not message:
        return message
    replacements = [
        ("P1 TO SERVE", "P1 发球"), ("P2 TO SERVE", "P2 发球"), ("AI TO SERVE", "AI 发球"),
        ("AI IS SERVING — WAIT", "AI 正在发球 — 请等待"), ("NORMAL SERVE", "普通发球"),
        ("LOB SERVE", "高吊发球"), ("SERVE FAULT", "发球失误"), ("SERVICE FAULT", "发球失误"),
        ("READY TO HIT", "可以击球"), ("BALL OUTGOING", "球正在飞向前墙"), ("SECOND BOUNCE", "两次落地"),
        ("FLOOR BEFORE FRONT WALL", "触前墙前先落地"), ("TOO FAR", "距离太远"), ("TOO HIGH", "球太高"),
        ("WRONG SIDE", "击球侧错误"), ("TOO EARLY", "挥拍太早"), ("TOO LATE", "挥拍太晚"),
        ("BALL NOT READY", "当前不能击球"), ("BAD SPACING / TIMING", "站位 / 时机不佳"),
        ("BODY INTERFERENCE", "身体阻挡"), ("ACCESS BLOCKED", "跑位路线受阻"),
        ("SWING SPACE AFFECTED", "挥拍空间受影响"), ("SWING PREVENTED", "挥拍被阻挡"),
        ("FRONT-WALL PATH BLOCKED", "前墙线路受阻"), ("POINT", "得分"), ("OUT", "出界"),
        ("TIN", "下界板"), ("AI DIFFICULTY:", "AI 难度："), ("normal serve", "普通发球"),
        ("lob serve", "高吊发球"), ("difficulty", "难度")
    ]
    out = str(message)
    for a, b in replacements:
        out = out.replace(a, b)
    return out


def _dim(surface):
    veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    veil.fill((4, 7, 10, 190))
    surface.blit(veil, (0, 0))


def _panel(surface, title, options, selected, subtitle=None):
    w, h = surface.get_size()
    panel_w = min(570, w - 100)
    row_h = 64
    panel_h = 150 + len(options) * row_h
    x = w // 2 - panel_w // 2
    y = h // 2 - panel_h // 2
    panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    pygame.draw.rect(panel, (14,18,24,244), panel.get_rect(), border_radius=22)
    pygame.draw.rect(panel, (82,94,110,255), panel.get_rect(), 2, border_radius=22)
    title_s = ui_font(40, True).render(title, True, (250,250,252))
    panel.blit(title_s, (panel_w//2-title_s.get_width()//2, 24))
    if subtitle:
        sub_s = ui_font(17).render(subtitle, True, (180,188,198))
        panel.blit(sub_s, (panel_w//2-sub_s.get_width()//2, 77))
    rects=[]
    top=108
    for i,label in enumerate(options):
        r=pygame.Rect(34, top+i*row_h, panel_w-68, 50)
        rects.append(pygame.Rect(x+r.x,y+r.y,r.w,r.h))
        active=i==selected
        pygame.draw.rect(panel, (32,42,54,245) if active else (22,27,34,220), r, border_radius=13)
        pygame.draw.rect(panel, (90,165,255) if active else (70,78,88), r, 2 if active else 1, border_radius=13)
        s=ui_font(22, active).render(label, True, (248,249,252))
        panel.blit(s, (r.x+18, r.centery-s.get_height()//2))
    surface.blit(panel,(x,y))
    return rects


def pause_menu(surface, clock, draw_game):
    page="pause"
    selected=0
    mouse_down=False
    while True:
        clock.tick(60)
        mouse=pygame.mouse.get_pos()
        if page=="pause":
            options=[tr("resume"),tr("settings"),tr("main_menu")]
        else:
            lang_value=tr("chinese") if get_language()=="zh" else tr("english")
            options=[f'{tr("language")}: {lang_value}', tr("back")]

        for event in pygame.event.get():
            if event.type==pygame.QUIT:
                return "quit"
            if event.type==pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_p):
                    if page=="settings":
                        page="pause"; selected=0
                    else:
                        return "resume"
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    selected=(selected+1)%len(options)
                elif event.key in (pygame.K_UP, pygame.K_w):
                    selected=(selected-1)%len(options)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if page=="pause":
                        if selected==0: return "resume"
                        if selected==1: page="settings"; selected=0
                        elif selected==2: return "menu"
                    else:
                        if selected==0: set_language("en" if get_language()=="zh" else "zh")
                        else: page="pause"; selected=0
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                mouse_down=True

        draw_game(); _dim(surface)
        rects=_panel(surface, tr("paused") if page=="pause" else tr("settings"), options, selected,
                     tr("pause_help") if page=="pause" else tr("setting_hint"))
        for i,r in enumerate(rects):
            if r.collidepoint(mouse): selected=i
        if mouse_down:
            mouse_down=False
            if 0<=selected<len(rects) and rects[selected].collidepoint(mouse):
                if page=="pause":
                    if selected==0: return "resume"
                    if selected==1: page="settings"; selected=0
                    elif selected==2: return "menu"
                else:
                    if selected==0: set_language("en" if get_language()=="zh" else "zh")
                    else: page="pause"; selected=0
        pygame.display.flip()
