import sys
import subprocess
from pathlib import Path
import pygame

from shared_ui import tr, ui_font, get_language, set_language, reload_settings

ROOT = Path(__file__).resolve().parent
MODE_DIR = ROOT / "modes"
ASSET_DIR = ROOT / "assets"
WIDTH, HEIGHT, FPS = 1100, 800, 60

MODE_DEFS = [
    ("vs_ai", "vs_ai_sub", MODE_DIR / "vs_ai" / "main.py", (80,155,255)),
    ("solo", "solo_sub", MODE_DIR / "solo" / "main.py", (235,185,75)),
    ("local_2p", "local_2p_sub", MODE_DIR / "local_2p" / "main.py", (245,95,105)),
]


def init_pygame():
    pygame.init(); pygame.font.init()
    screen=pygame.display.set_mode((WIDTH,HEIGHT))
    pygame.display.set_caption("Squash Master / 壁球大师")
    return screen


def load_background():
    path=ASSET_DIR/"menu_court.png"
    try:
        img=pygame.image.load(str(path)).convert()
        return pygame.transform.smoothscale(img,(WIDTH,HEIGHT))
    except Exception:
        return None


def alpha_panel(surface, rect, color, radius=18):
    layer=pygame.Surface((rect.width,rect.height),pygame.SRCALPHA)
    pygame.draw.rect(layer,color,layer.get_rect(),border_radius=radius)
    surface.blit(layer,rect.topleft)


def run_mode(mode_path):
    """Launch a game mode without destroying the launcher window.

    The old implementation called pygame.display.quit() before starting the
    child mode, then recreated the display afterwards. On macOS that can
    propagate a window-close / QUIT event back to the launcher, so selecting
    "Main Menu" appears to quit the entire game.

    Keep the launcher window alive in the background instead. The selected
    mode owns its own child-process window. When that process ends, the menu
    is still alive and simply becomes active again.
    """
    if not mode_path.exists():
        return

    # Remove stale input before entering the child mode.
    pygame.event.clear()

    subprocess.run(
        [sys.executable, str(mode_path)],
        cwd=str(mode_path.parent),
        check=False
    )

    # The child may have changed the language setting.
    reload_settings()

    # Discard key/mouse/window events generated while the launcher was
    # inactive. In particular this avoids a stale ESC/QUIT event immediately
    # closing the menu after returning from a match.
    pygame.event.clear()

    # Restore the launcher's caption/focus state.
    pygame.display.set_caption("Squash Master / 壁球大师")


def settings_page(screen, clock, background):
    selected=0
    while True:
        clock.tick(FPS); mouse=pygame.mouse.get_pos()
        lang_label=tr("chinese") if get_language()=="zh" else tr("english")
        items=[f"{tr('language')}: {lang_label}",tr("back")]
        rects=[pygame.Rect(WIDTH//2-270,350,540,62),pygame.Rect(WIDTH//2-270,432,540,62)]
        for i,r in enumerate(rects):
            if r.collidepoint(mouse): selected=i
        for event in pygame.event.get():
            if event.type==pygame.QUIT: return "quit"
            if event.type==pygame.KEYDOWN:
                if event.key==pygame.K_ESCAPE: return "back"
                if event.key in (pygame.K_DOWN,pygame.K_s,pygame.K_UP,pygame.K_w): selected=1-selected
                if event.key in (pygame.K_RETURN,pygame.K_SPACE):
                    if selected==0: set_language("en" if get_language()=="zh" else "zh")
                    else: return "back"
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                if rects[0].collidepoint(event.pos): set_language("en" if get_language()=="zh" else "zh")
                elif rects[1].collidepoint(event.pos): return "back"

        if background: screen.blit(background,(0,0))
        else: screen.fill((22,27,32))
        veil=pygame.Surface((WIDTH,HEIGHT),pygame.SRCALPHA); veil.fill((6,9,13,165)); screen.blit(veil,(0,0))
        title=ui_font(58,True).render(tr("project"),True,(250,250,252)); screen.blit(title,(WIDTH//2-title.get_width()//2,88))
        section=ui_font(30,True).render(tr("settings"),True,(225,230,236)); screen.blit(section,(WIDTH//2-section.get_width()//2,205))
        hint=ui_font(18).render(tr("setting_hint"),True,(180,188,198)); screen.blit(hint,(WIDTH//2-hint.get_width()//2,252))
        for i,(r,label) in enumerate(zip(rects,items)):
            active=i==selected
            alpha_panel(screen,r,(18,24,31,235) if active else (16,20,26,210),15)
            pygame.draw.rect(screen,(80,155,255) if active else (82,90,100),r,2 if active else 1,border_radius=15)
            s=ui_font(23,active).render(label,True,(247,248,250)); screen.blit(s,(r.x+22,r.centery-s.get_height()//2))
        footer=ui_font(17).render(tr("menu_hint"),True,(200,206,214)); screen.blit(footer,(WIDTH//2-footer.get_width()//2,HEIGHT-46))
        pygame.display.flip()


def menu_loop():
    screen=init_pygame(); clock=pygame.time.Clock(); background=load_background(); selected=0; running=True
    while running:
        clock.tick(FPS)
        screen=pygame.display.get_surface()
        if screen is None:
            screen=pygame.display.set_mode((WIDTH,HEIGHT)); pygame.display.set_caption("Squash Master / 壁球大师"); background=load_background()

        box_w,box_h=650,92; x=WIDTH//2-box_w//2; first_y=280; gap=108
        mode_rects=[pygame.Rect(x,first_y+i*gap,box_w,box_h) for i in range(3)]
        settings_rect=pygame.Rect(WIDTH//2-205,628,195,56); quit_rect=pygame.Rect(WIDTH//2+10,628,195,56)
        all_rects=mode_rects+[settings_rect,quit_rect]
        mouse=pygame.mouse.get_pos()
        for i,r in enumerate(all_rects):
            if r.collidepoint(mouse): selected=i

        for event in pygame.event.get():
            if event.type==pygame.QUIT: running=False
            elif event.type==pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE,pygame.K_q): running=False
                elif event.key in (pygame.K_DOWN,pygame.K_s): selected=(selected+1)%len(all_rects)
                elif event.key in (pygame.K_UP,pygame.K_w): selected=(selected-1)%len(all_rects)
                elif event.key in (pygame.K_RETURN,pygame.K_SPACE):
                    if selected<3: run_mode(MODE_DEFS[selected][2])
                    elif selected==3:
                        if settings_page(screen,clock,background)=="quit": running=False
                    else: running=False
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                for i,r in enumerate(all_rects):
                    if r.collidepoint(event.pos):
                        selected=i
                        if i<3: run_mode(MODE_DEFS[i][2])
                        elif i==3:
                            if settings_page(screen,clock,background)=="quit": running=False
                        else: running=False
                        break

        if background: screen.blit(background,(0,0))
        else: screen.fill((22,27,32))
        veil=pygame.Surface((WIDTH,HEIGHT),pygame.SRCALPHA); veil.fill((6,9,13,155)); screen.blit(veil,(0,0))
        title=ui_font(64,True).render(tr("project"),True,(250,250,252)); screen.blit(title,(WIDTH//2-title.get_width()//2,58))
        subtitle=ui_font(25,True).render(tr("select_mode"),True,(210,218,228)); screen.blit(subtitle,(WIDTH//2-subtitle.get_width()//2,150))

        for i,(key,sub_key,_,accent) in enumerate(MODE_DEFS):
            rect=mode_rects[i]; active=selected==i
            alpha_panel(screen,rect,(17,22,29,240) if active else (14,18,24,210),18)
            pygame.draw.rect(screen,accent if active else (76,84,94),rect,3 if active else 1,border_radius=18)
            pygame.draw.rect(screen,accent,pygame.Rect(rect.x,rect.y,8,rect.height),border_radius=8)
            label=ui_font(28,True).render(tr(key),True,(250,250,252)); sub=ui_font(17).render(tr(sub_key),True,(184,192,201))
            screen.blit(label,(rect.x+32,rect.y+17)); screen.blit(sub,(rect.x+33,rect.y+57))

        for idx,(rect,key) in enumerate([(settings_rect,"settings"),(quit_rect,"quit")],start=3):
            active=selected==idx
            alpha_panel(screen,rect,(20,27,35,235) if active else (15,19,25,205),14)
            pygame.draw.rect(screen,(100,165,245) if active else (78,86,96),rect,2 if active else 1,border_radius=14)
            s=ui_font(21,active).render(tr(key),True,(245,247,250)); screen.blit(s,(rect.centerx-s.get_width()//2,rect.centery-s.get_height()//2))

        current_lang=tr("chinese") if get_language()=="zh" else tr("english")
        lang=ui_font(16).render(f"{tr('language')}: {current_lang}",True,(198,204,212)); screen.blit(lang,(20,HEIGHT-34))
        hint=ui_font(16).render(tr("menu_hint"),True,(198,204,212)); screen.blit(hint,(WIDTH-hint.get_width()-20,HEIGHT-34))
        pygame.display.flip()
    pygame.quit()


if __name__=="__main__":
    menu_loop()
