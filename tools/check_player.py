"""Optional offline browser test. Pass --full to check all 312 displayed timestamps."""

from playwright.sync_api import sync_playwright
from pathlib import Path
import sys
import os

base = Path(__file__).resolve().parents[1]
root = base / ".work"
root.mkdir(exist_ok=True)
os.environ["TEMP"] = os.environ["TMP"] = os.environ["TMPDIR"] = str(root)


def launch(browser):
    return browser.chromium.launch(
        executable_path=os.getenv(
            "CHROME_BIN", "C:/Program Files/Google/Chrome/Application/chrome.exe"
        ),
        headless=True,
        args=[
            "--disable-background-networking",
            "--disable-sync",
            "--disable-extensions",
            "--no-first-run",
            "--disable-breakpad",
            "--disable-crash-reporter",
            "--disable-default-apps",
            "--disable-component-update",
        ],
    )


with sync_playwright() as ps:
    b = launch(ps)
    print(b.version, flush=True)
    context = b.new_context(
        viewport={"width": 1440, "height": 900}, accept_downloads=False, offline=True
    )
    page = context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script("""window.shown=[];
    const original=HTMLVideoElement.prototype.requestVideoFrameCallback;
    HTMLVideoElement.prototype.requestVideoFrameCallback=function(cb){
        return original.call(this,(t,m)=>{window.shown.push(Math.round(m.mediaTime*60)-12);cb(t,m);});
    };""")
    page.goto((base / "index.html").as_uri())
    page.wait_for_function("window.shown.at(-1)===135")

    def snap(name):
        page.screenshot(path=root / ("ui-" + name + ".png"))

    def expect(f):
        page.wait_for_function(
            "n=>window.shown.at(-1)===n && !document.querySelector('video').seeking", arg=f
        )
        value = page.locator("#frame").input_value()
        assert int(value) == f, (value, f)

    expect(135)
    snap("desktop")
    page.click("#toggle")
    page.wait_for_function("window.shown.at(-1)>=2 && window.shown.at(-1)<100")
    page.keyboard.press("Space")
    page.wait_for_function("document.querySelector('video').paused")
    page.click('[data-frame="41"]')
    expect(41)
    page.keyboard.press("ArrowRight")
    expect(42)
    page.keyboard.press("ArrowLeft")
    expect(41)
    page.locator("#frame").fill("F024")
    page.keyboard.press("Enter")
    expect(24)
    page.click('[data-view="wipe"]')
    page.wait_for_function(
        "document.querySelector('video').videoWidth===3840 && document.querySelector('video').readyState>=2"
    )
    expect(24)
    page.locator("#divider").evaluate("el=>{el.value=350;el.dispatchEvent(new Event('input'));}")
    snap("wipe")
    page.click('[data-zoom="4"]')
    page.keyboard.press("ArrowRight")
    expect(25)
    snap("zoom")
    page.keyboard.press("ArrowLeft")
    expect(24)
    page.click('[data-zoom="1"]')
    page.click('[data-view="scene"]')
    page.wait_for_function(
        "document.querySelector('video').currentSrc.endsWith('Preview.mp4') && document.querySelector('video').readyState>=2"
    )
    expect(24)
    page.click('[data-view="solo"]')
    page.wait_for_function(
        "document.querySelector('video').currentSrc.endsWith('Isolated.mp4') && document.querySelector('video').readyState>=2"
    )
    expect(24)
    page.click('[data-frame="135"]')
    expect(135)
    snap("solo")

    def confirm_assets(high):
        links = page.locator("[data-asset]").evaluate_all(
            "nodes=>nodes.map(a=>[a.dataset.asset,a.getAttribute('href'),a.download])"
        )
        assert len(links) == 4
        for asset, href, download in links:
            assert href == ("output/4K/" if high else "output/") + asset
            assert (base / href).is_file(), href
            assert download == (asset.replace(".", "-4K.") if high else asset)

    def uhd_mode():
        page.evaluate("window.shown.length=0")
        page.click('[data-view="uhd"]')
        page.wait_for_function("""()=>{
            const v=document.querySelector("video");
            return v.currentSrc.endsWith("4K/Isolated.mp4") &&
                  v.videoWidth===3840 && v.videoHeight===2160 && v.readyState>=2;
        }""")
        assert page.locator("#delivery").input_value() == "4k"
        assert page.locator("#dimensions").text_content() == "3840 × 2160"
        assert not page.locator("#divider").is_visible()
        confirm_assets(True)

    if (base / "output/4K/Isolated.mp4").is_file() or "--uhd" in sys.argv:
        uhd_mode()
        expect(135)
        snap("uhd")
        page.click('[data-zoom="4"]')
        assert page.locator("video").evaluate("v=>v.style.transform.startsWith('scale(4)')")
        gate = page.locator("#gate").bounding_box()
        x, y = gate["x"] + gate["width"] * 0.5, gate["y"] + gate["height"] * 0.5
        before = page.locator("video").evaluate("v=>v.style.transform")
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + gate["width"] * 0.44, y)
        page.mouse.up()
        assert before != page.locator("video").evaluate("v=>v.style.transform")
        page.keyboard.press("ArrowRight")
        expect(136)
        snap("uhd-zoom")
        zoomed = page.locator("video").evaluate("v=>v.style.transform")
        page.evaluate("window.shown.length=0")
        page.click('[data-view="solo"]')
        page.wait_for_function("document.querySelector('video').videoWidth===1920")
        expect(136)
        assert page.locator("video").evaluate("v=>v.style.transform") == zoomed
        uhd_mode()
        expect(136)
        assert page.locator("video").evaluate("v=>v.style.transform") == zoomed
        page.mouse.dblclick(x, y)
        assert page.locator("video").evaluate("v=>v.style.transform==='none'")
        page.keyboard.press("ArrowLeft")
        expect(135)
        page.select_option("#delivery", "hd")
        confirm_assets(False)
        page.select_option("#delivery", "4k")
        confirm_assets(True)
        page.evaluate("window.shown.length=0")
        page.click('[data-view="solo"]')
        page.wait_for_function("document.querySelector('video').videoWidth===1920")
        expect(135)
        confirm_assets(False)

    page.select_option("#rate", "0.25")
    page.click("#loop")
    assert page.locator("video").evaluate("v=>v.loop && v.playbackRate===0.25")
    page.click("#loop")
    page.click('[data-view="compare"]')
    page.wait_for_function(
        "document.querySelector('video').currentSrc.endsWith('Compare.mp4') && document.querySelector('video').readyState>=2"
    )
    page.keyboard.press("End")
    expect(299)
    page.keyboard.press("Home")
    expect(-12)
    page.locator("#frame").fill("0")
    page.keyboard.press("Enter")
    expect(0)
    assert page.locator("#timecode").text_content() == "01:50.000"
    for w, h in [(1440, 900), (1280, 720), (1024, 768), (390, 844), (320, 620)]:
        page.set_viewport_size({"width": w, "height": h})
        info = page.evaluate(
            "()=>[document.documentElement.scrollWidth,document.documentElement.scrollHeight]"
        )
        print(w, h, info, flush=True)
        assert info[0] <= w
        if w == 390:
            page.click('[data-frame="135"]')
            expect(135)
            snap("mobile")
    page.set_viewport_size({"width": 1280, "height": 720})

    def verify_frames(label):
        status = page.evaluate("""async()=>{
          const video=document.querySelector('video'), seek=document.getElementById('seek');
          const out=[];
          for(let f=-12;f<300;f++){
            const seen=new Promise(resolve=>{
              let done=false;
              function onframe(t,m) {
                const n=Math.round(m.mediaTime*60)-12;
                if(n===f){resolve(n); done=true;}
                else if(!done)video.requestVideoFrameCallback(onframe)
              }
              video.requestVideoFrameCallback(onframe);
              setTimeout(()=>{if(!done){done=true;resolve(-999)}},4000);
            });
            seek.value=f;
            seek.dispatchEvent(new Event('input'));
            const got=await seen;
            out.push(got);
            if(got!==f)break;
          }
          return out;
        }""")
        print(label, "precise displayed frames", len(status), status[:6], status[-5:], flush=True)
        assert status == list(range(-12, 300))

    if "--full" in sys.argv:
        verify_frames("HD")
    if "--uhd" in sys.argv:
        uhd_mode()
        page.click('[data-frame="135"]')
        expect(135)
        verify_frames("UHD")
    print("errors", errors, flush=True)
    assert not errors
    b.close()
