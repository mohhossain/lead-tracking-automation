from __future__ import annotations

import html
import os
import re
from urllib.parse import quote


def _is_safe_url(url: str) -> bool:
    return url.startswith(("https://", "http://"))


def build_email_parts(
    *,
    business_name: str,
    recipient_email: str,
    subject: str,
    body_text: str,
    demo_url: str | None = None,
    booking_url: str | None = None,
    lead_id: int | None = None,
) -> tuple[str, str]:
    demo_base = (demo_url or os.getenv("DEMO_URL", "https://omnaslabs.com/demo")).strip()
    booking_raw = (
        booking_url
        or os.getenv("BOOKING_URL")
        or os.getenv("CALENDLY_URL", "")
    ).strip()
    opt_out_email = os.getenv("OPT_OUT_MAILTO", "mohammad@omnaslabs.com").strip()

    postal = os.getenv("POSTAL_ADDRESS", "").strip() or "Queens, NY"

    sep = "&" if "?" in demo_base else "?"
    params = ["ref=outreach"]
    if lead_id is not None:
        params.append(f"lead={lead_id}")
    if business_name:
        params.append(f"co={quote(business_name)}")
    demo_link = f"{demo_base}{sep}{'&'.join(params)}" if _is_safe_url(demo_base) else ""
    booking_link = booking_raw if _is_safe_url(booking_raw) else ""

    paragraphs = [
        p.strip() for p in re.split(r"\n\s*\n", (body_text or "").strip()) if p.strip()
    ]
    plain_paras = "\n\n".join(paragraphs)

    cta_plain_lines = []
    if demo_link:
        cta_plain_lines.append(f"View demo walkthrough: {demo_link}")
    if booking_link:
        cta_plain_lines.append(f"Book 15-min call: {booking_link}")
    cta_plain = "\n".join(cta_plain_lines)

    unsub_mailto = f"mailto:{opt_out_email}?subject={quote(f'Unsubscribe: {recipient_email}')}"
    plain_text = (
        f"{plain_paras}\n\n"
        f"{cta_plain}\n\n"
        "--\n"
        "Mohammad Hossain — Founder, Omnas Labs\n"
        f"{postal} | omnaslabs.com | 929-262-1882\n"
        f"Opt out: reply 'unsubscribe' or email {opt_out_email}"
    ).strip()

    html_paras = "\n".join(
        f'<p style="margin:0 0 14px 0;color:#1f2937;font-size:15px;line-height:1.6;">{html.escape(p)}</p>'
        for p in paragraphs
    )

    buttons = []
    if demo_link:
        buttons.append(
            f'<a href="{html.escape(demo_link)}" '
            'style="display:inline-block;background:#111827;color:#ffffff;text-decoration:none;'
            'padding:11px 18px;border-radius:6px;font-size:14px;font-weight:600;margin-right:10px;">'
            "See Demo Walkthrough</a>"
        )
    if booking_link:
        buttons.append(
            f'<a href="{html.escape(booking_link)}" '
            'style="display:inline-block;background:#ffffff;color:#111827;text-decoration:none;'
            'padding:10px 16px;border-radius:6px;font-size:14px;font-weight:600;border:1px solid #cbd5e1;">'
            "Book 15-Min Call</a>"
        )

    cta_html = (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:20px 0 6px 0;">'
        f'<tr><td style="padding:0;">{"".join(buttons)}</td></tr></table>'
        if buttons
        else ""
    )

    safe_biz = html.escape(business_name or "your team")
    html_text = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#f4f4f5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
      <tr>
        <td align="center">
          <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border:1px solid #e4e4e7;border-radius:8px;padding:28px;">
            <tr>
              <td>
                <div style="font-size:12px;letter-spacing:0.08em;text-transform:uppercase;color:#52525b;margin-bottom:16px;">
                  Omnas Labs · {safe_biz}
                </div>
                {html_paras}
                {cta_html}
                <hr style="border:none;border-top:1px solid #e4e4e7;margin:24px 0 16px 0;">
                <div style="font-size:13px;line-height:1.5;color:#3f3f46;">
                  <strong>Mohammad Hossain</strong> — Founder, Omnas Labs<br>
                  {html.escape(postal)} · <a href="https://omnaslabs.com" style="color:#111827;">omnaslabs.com</a> · 929-262-1882
                </div>
                <div style="font-size:12px;line-height:1.5;color:#71717a;margin-top:12px;">
                  Don't want follow-ups? <a href="{html.escape(unsub_mailto)}" style="color:#52525b;">Unsubscribe</a> or reply “unsubscribe”.
                </div>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>"""

    return plain_text, html_text