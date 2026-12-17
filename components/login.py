"""F1 TV login page — public route, gateway to the dashboard.

The form posts to `/auth/login`, which calls FastF1's F1 TV sign-in and stores
the token on the server. `app.server.before_request` blocks unauthenticated
access to every route except `/`, `/login`, `/auth/*`, `/_dash-*` and
`/assets/*`.
"""

from __future__ import annotations

import base64

from dash import dcc, html

_BRAND_MARK_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" width="34" height="32" viewBox="0 0 31 32">
  <path d="M0 27 L9 5 L13 5 L4 27 Z" fill="#E10600"/>
  <path d="M9 27 L18 5 L22 5 L13 27 Z" fill="#E10600" fill-opacity="0.72"/>
  <path d="M18 27 L27 5 L31 5 L22 27 Z" fill="#E10600" fill-opacity="0.44"/>
</svg>
""".strip()


def login_layout(
    error: str | None = None,
    next_url: str = "/dash",
    token_ready: bool = False,
) -> html.Div:
    """Login form centered on the dark pit-wall background."""
    brand_payload = base64.b64encode(_BRAND_MARK_SVG.encode("utf-8")).decode("ascii")

    error_el = None
    if error:
        error_el = html.Div(
            className="pw-login-error",
            role="alert",
            children=[
                html.Span("\u26A0", className="pw-login-error-icon", **{"aria-hidden": "true"}),
                html.Span(error, className="pw-login-error-msg"),
            ],
        )

    return html.Div(
        className="pw-login-page",
        children=[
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
                            html.H1(
                                "Sign in to F1 TV",
                                className="pw-login-title",
                            ),
                            html.P(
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
                                                name="username",
                                                type="email",
                                                autoComplete="username",
                                                autoFocus=True,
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
                                                name="password",
                                                type="password",
                                                autoComplete="current-password",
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

                            # Stored-token continuation (CLI fallback flow)
                            html.Form(
                                className="pw-login-stored pw-login-stored-primary",
                                action="/auth/login",
                                method="POST",
                                children=[
                                    dcc.Input(type="hidden", name="next", value=next_url),
                                    dcc.Input(type="hidden", name="use_stored", value="1"),
                                    html.Button(
                                        "Continue with saved F1 TV token",
                                        type="submit",
                                        className="pw-btn pw-btn-primary pw-login-submit pw-login-submit-stored",
                                    ),
                                ],
                            )
                            if token_ready
                            else None,

                            # CLI fallback hint
                            html.Div(
                                className="pw-login-hint",
                                children=[
                                    html.Span(
                                        "Direct email/password login may not work with F1 TV. "
                                        "Recommended flow: ",
                                        className="pw-login-hint-text",
                                    ),
                                    html.Code(
                                        "venv\\Scripts\\python -m fastf1 auth f1tv --authenticate",
                                        className="pw-login-hint-code",
                                    ),
                                    html.Span(
                                        " first, then click \"Continue with saved F1 TV token\" above.",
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
