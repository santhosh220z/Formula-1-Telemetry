"""F1 TV login page — public route, gateway to the dashboard.

Validates that an F1 TV auth token exists (via `fastf1 auth f1tv --status`)
before granting access to `/dash`. No client-side bypass: `app.server.before_request`
blocks unauthenticated access to every route except `/`, `/login`, `/auth/*`,
`/_dash-*`, and `/assets/*`.
"""

from __future__ import annotations

import base64

from dash import html, dcc

from components import theme

_BRAND_MARK_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="34" height="32" viewBox="0 0 31 32">
  <path d="M0 27 L9 5 L13 5 L4 27 Z" fill="#E10600"/>
  <path d="M9 27 L18 5 L22 5 L13 27 Z" fill="#E10600" fill-opacity="0.72"/>
  <path d="M18 27 L27 5 L31 5 L22 27 Z" fill="#E10600" fill-opacity="0.44"/>
</svg>
""".strip()


def login_layout(error: str | None = None, next_url: str = "/dash") -> html.Div:
    """Login form centered on the dark pit-wall background."""
    brand_payload = base64.b64encode(_BRAND_MARK_SVG.encode("utf-8")).decode("ascii")

    error_el = None
    if error:
        error_el = html.Div(
            className="pw-login-error",
            children=[
                html.Span("\u26A0", className="pw-login-error-icon"),
                html.Span(error, className="pw-login-error-msg"),
            ],
        )

    return html.Div(
        className="pw-login-page",
        children=[
            dcc.Location(id="login-url", refresh=False),
            html.Div(
                className="pw-login-wrapper",
                children=[
                    html.Div(
                        className="pw-login-card pw-anim-enter pw-anim-enter-1",
                        children=[
                            # Brand
                            html.Div(
                                className="pw-login-brand",
                                children=[
                                    html.Img(
                                        src="data:image/svg+xml;base64,"
                                        + brand_payload,
                                        alt="Pit Wall Telemetry mark",
                                        className="pw-login-brand-mark",
                                    ),
                                    html.Div(
                                        "Pit Wall Telemetry",
                                        className="pw-login-brand-name",
                                    ),
                                    html.Div(
                                        "F1 Telemetry Console",
                                        className="pw-login-brand-sub",
                                    ),
                                ],
                            ),

                            # Heading
                            html.Div(
                                "Sign in to F1 TV",
                                className="pw-login-title",
                            ),
                            html.Div(
                                "Telemetry data requires an authenticated F1 TV "
                                "account. Sign in once to access the console.",
                                className="pw-login-sub",
                            ),

                            # Error state
                            error_el,

                            # Form — posts to Flask /auth/login endpoint
                            html.Form(
                                className="pw-login-form",
                                action="/auth/login",
                                method="POST",
                                children=[
                                    dcc.Input(
                                        type="hidden",
                                        name="next",
                                        value=next_url,
                                    ),
                                    html.Div(
                                        className="pw-login-field",
                                        children=[
                                            html.Label(
                                                "F1 TV email",
                                                className="pw-login-label",
                                                htmlFor="login-email",
                                            ),
                                            dcc.Input(
                                                id="login-email",
                                                type="email",
                                                placeholder="name@example.com",
                                                className="pw-login-input",
                                                required=True,
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="pw-login-field",
                                        children=[
                                            html.Label(
                                                "Password",
                                                className="pw-login-label",
                                                htmlFor="login-password",
                                            ),
                                            dcc.Input(
                                                id="login-password",
                                                type="password",
                                                placeholder="\u2022\u2022\u2022\u2022\u2022\u2022",
                                                className="pw-login-input",
                                                required=True,
                                            ),
                                        ],
                                    ),
                                    html.Button(
                                        "Sign in",
                                        type="submit",
                                        className="pw-btn pw-btn-primary pw-login-submit",
                                    ),
                                ],
                            ),

                            # CLI hint
                            html.Div(
                                className="pw-login-hint",
                                children=[
                                    html.Span(
                                        "Haven't signed in yet? Run:  ",
                                        className="pw-login-hint-text",
                                    ),
                                    html.Code(
                                        "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate",
                                        className="pw-login-hint-code",
                                    ),
                                    html.Span(
                                        ", then return here.",
                                        className="pw-login-hint-text",
                                    ),
                                ],
                            ),

                            # Back to landing
                            html.Div(
                                className="pw-login-back",
                                children=[
                                    html.A(
                                        "\u2190 Back to landing",
                                        href="/",
                                        className="pw-login-back-link",
                                    )
                                ],
                            ),
                        ],
                    )
                ],
            ),
        ],
    )
