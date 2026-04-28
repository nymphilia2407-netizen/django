import os

from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter

import chat.routing
from chat.middleware import JWTAuthMiddleware

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'bigHW.settings')

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter({
    # HTTP 请求
    "http": django_asgi_app,

    # WebSocket 请求
    "websocket": JWTAuthMiddleware(
        URLRouter(
            chat.routing.websocket_urlpatterns
        )
    ),
})