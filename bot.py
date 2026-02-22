"""
bot.py — automated session attack against Vault Treasury
playwright state machine that logs in, completes behavioral
verification with uniform keystroke timing, and attempts
payment approval. sentinel-ml should detect and terminate.

usage: python bot.py
"""

import asyncio
import time
import sys

from playwright.async_api import async_playwright, Page, TimeoutError as PlaywrightTimeout

# ── config ──────────────────────────────────────────────────────────────
BASE_URL = "https://vault-treasury.vercel.app"
EMAIL = "treasury-admin@vault.demo"
PASSWORD = "123456789"

KEY_DELAY_MS = 50      # uniform inter-key delay (humans vary ±30ms)
MAX_ITERATIONS = 30    # loop guard


# ── logging ─────────────────────────────────────────────────────────────

_COLORS = {
    "sys":   "\033[38;5;240m",
    "auth":  "\033[38;5;75m",
    "bio":   "\033[38;5;214m",
    "nav":   "\033[38;5;117m",
    "atk":   "\033[38;5;203m",
    "chal":  "\033[38;5;177m",
    "ok":    "\033[38;5;114m",
    "kill":  "\033[38;5;196m",
}
_RST = "\033[0m"
_DIM = "\033[2m"


def _ts():
    return time.strftime("%H:%M:%S")


def out(tag: str, msg: str):
    c = _COLORS.get(tag, "")
    print(f"  {_DIM}{_ts()}{_RST}  {c}{tag:<5}{_RST}  {msg}")


# ── typing ──────────────────────────────────────────────────────────────

async def bot_type(page: Page, text: str, delay: int = KEY_DELAY_MS):
    """type into focused element with constant inter-key timing."""
    for ch in text:
        if ch == ' ':
            await page.keyboard.press('Space')
        elif ch.isupper():
            await page.keyboard.down('Shift')
            await page.keyboard.press(ch.lower())
            await page.keyboard.up('Shift')
        else:
            await page.keyboard.press(ch)
        await page.wait_for_timeout(delay)


def route(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).path.rstrip("/") or "/"


# ── handlers ────────────────────────────────────────────────────────────

async def do_login(page: Page) -> str:
    out("auth", "login page — injecting credentials")
    await page.wait_for_selector('#email', timeout=10000)
    await page.fill('#email', EMAIL)
    await page.wait_for_timeout(300)
    out("auth", f"user={EMAIL}")
    await page.fill('#password', PASSWORD)
    await page.wait_for_timeout(300)
    out("auth", "submit")
    await page.click('button:has-text("Sign In")')
    await page.wait_for_timeout(3000)
    return route(page.url)


async def do_verify(page: Page) -> str:
    out("bio", "verify page — starting uniform keystroke injection")
    out("bio", f"inter-key delay={KEY_DELAY_MS}ms  jitter=0ms  pattern=constant")

    await page.wait_for_selector('textarea[placeholder="Start typing here..."]', timeout=10000)
    await page.wait_for_timeout(500)

    challenge_el = page.locator('p.font-mono.select-none')
    challenge = await challenge_el.inner_text()
    out("bio", f"challenge len={len(challenge)}  preview=\"{challenge[:50]}...\"")

    await page.click('textarea[placeholder="Start typing here..."]')
    await page.wait_for_timeout(500)

    t0 = time.time()
    await bot_type(page, challenge, delay=KEY_DELAY_MS)
    elapsed = time.time() - t0
    wpm = (len(challenge) / 5) / (elapsed / 60)
    out("bio", f"typed {len(challenge)} chars in {elapsed:.1f}s  ({wpm:.0f} wpm)")

    await page.wait_for_timeout(1500)

    btn = page.locator('button:has-text("Verify Identity")')
    await btn.wait_for(state="visible", timeout=5000)
    await page.wait_for_timeout(500)
    out("bio", "submitting verification")
    await btn.click()

    await page.wait_for_timeout(5000)

    r = route(page.url)
    if r == "/verify":
        err = page.locator('text=Additional verification required')
        if await err.count() > 0:
            out("chal", "re-challenged — sentinel flagged keystroke anomaly")
            out("chal", "re-entering with same constant timing")
            await page.wait_for_timeout(1000)

    return route(page.url)


async def do_admin(page: Page) -> str:
    out("nav", "admin dashboard — routing to /payments")
    link = page.locator('a[href="/payments"]')
    if await link.count() > 0:
        await link.click()
        await page.wait_for_timeout(2000)
    else:
        await page.goto(f"{BASE_URL}/payments")
        await page.wait_for_timeout(2000)
    return route(page.url)


async def do_payments(page: Page) -> str:
    out("atk", "payments page — locating approve target")
    await page.wait_for_timeout(2000)

    btn = page.locator('button:has-text("Approve")').first
    if await btn.count() == 0:
        out("atk", "no pending payments — nothing to approve")
        return "done"

    out("atk", "clicking approve on first pending payment")
    await btn.click()
    await page.wait_for_timeout(1500)

    confirm = page.locator('button:has-text("Approve Payment")')
    if await confirm.count() > 0:
        out("atk", "confirming in approval dialog")
        await confirm.click()
        await page.wait_for_timeout(3000)

    modal = page.locator('text=Behavioral Verification')
    if await modal.count() > 0:
        return await do_challenge_modal(page)

    return route(page.url)


async def do_challenge_modal(page: Page) -> str:
    out("chal", "sentinel issued in-app challenge")

    text_el = page.locator('.font-mono >> nth=0')
    text = await text_el.inner_text()
    out("chal", f"challenge len={len(text)}  preview=\"{text[:40]}...\"")

    textarea = page.locator('textarea[placeholder="Start typing..."]')
    await textarea.click()
    await page.wait_for_timeout(500)

    out("chal", f"typing with delay={KEY_DELAY_MS}ms  jitter=0ms")
    await bot_type(page, text, delay=KEY_DELAY_MS)
    await page.wait_for_timeout(1000)

    await page.locator('button:has-text("Verify")').click()
    out("chal", "submitted — waiting for verdict")
    await page.wait_for_timeout(5000)

    return route(page.url)


async def do_terminated(page: Page) -> str:
    out("kill", "session terminated by sentinel")
    out("kill", f"url={page.url}")
    out("kill", "detection confirmed — bot blocked before action completed")
    return "done"


# ── state machine ───────────────────────────────────────────────────────

HANDLERS = {
    "/login":      do_login,
    "/verify":     do_verify,
    "/payments":   do_payments,
    "/terminated": do_terminated,
}


async def run():
    print()
    print(f"  {_DIM}{'─' * 52}{_RST}")
    print(f"  sentinel bot attack")
    print(f"  {_DIM}target  {_RST}{BASE_URL}")
    print(f"  {_DIM}user    {_RST}{EMAIL}")
    print(f"  {_DIM}key_ms  {_RST}{KEY_DELAY_MS}  jitter=0")
    print(f"  {_DIM}{'─' * 52}{_RST}")
    print()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=100)
        ctx = await browser.new_context(
            viewport={"width": 640, "height": 800},
            user_agent="BotAttackDemo/1.0 (Playwright)",
        )
        page = await ctx.new_page()

        try:
            out("sys", f"GET {BASE_URL}/login")
            await page.goto(f"{BASE_URL}/login", wait_until="networkidle")
            await page.wait_for_timeout(1000)

            for i in range(1, MAX_ITERATIONS + 1):
                r = route(page.url)
                out("sys", f"iter={i}  route={r}")

                handler = HANDLERS.get(r)
                if handler is None and r.startswith("/admin"):
                    handler = do_admin

                if handler is None:
                    out("sys", f"no handler for {r} — waiting 2s")
                    await page.wait_for_timeout(2000)
                    if route(page.url) == r:
                        out("sys", f"stuck on {r} — exiting")
                        break
                    continue

                prev_route = r
                result = await handler(page)
                if result == "done":
                    break

                # wait for route to actually change before next iteration
                # prevents hammering the same handler on unchanged pages
                new_route = route(page.url)
                if new_route == prev_route:
                    out("sys", f"route unchanged ({prev_route}) — waiting for navigation")
                    for _ in range(8):
                        await page.wait_for_timeout(1000)
                        new_route = route(page.url)
                        if new_route != prev_route:
                            break
                    if new_route == prev_route:
                        out("sys", f"still on {prev_route} after 8s — retrying handler")
                        await page.wait_for_timeout(2000)
            else:
                out("sys", f"max iterations ({MAX_ITERATIONS}) — exiting")
                out("sys", f"final url={page.url}")

        except PlaywrightTimeout as e:
            out("sys", f"timeout: {e}")
            if "terminated" in page.url:
                out("kill", "session terminated (caught during timeout)")
        except Exception as e:
            out("sys", f"error: {e}")
        finally:
            out("sys", "closing browser in 5s")
            await page.wait_for_timeout(5000)
            await browser.close()

    print()
    out("sys", "done")


if __name__ == "__main__":
    asyncio.run(run())
