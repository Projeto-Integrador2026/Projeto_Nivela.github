"""Funções de apoio para o log de autenticação (item 5.1) e para o django-axes (item 7)."""


def obter_ip_cliente(request):
    """Descobre o IP de quem está fazendo a requisição, sem confiar em cabeçalho forjável.

    Ordem de confiança:
    1. CF-Connecting-IP: a borda (Cloudflare, na frente do Render) sobrescreve
       esse cabeçalho com o IP real de quem conectou, então o cliente não
       consegue falsificá-lo quando a requisição passa pela borda.
    2. REMOTE_ADDR: IP da conexão TCP. Em desenvolvimento local é o IP do
       próprio navegador.

    X-Forwarded-For NÃO é usado: o cliente pode enviar esse cabeçalho com
    qualquer valor e o proxy apenas acrescenta o IP dele ao final, então o
    primeiro item da lista é controlado por quem ataca.

    Esta função é a fonte única do IP: o log de autenticação e o django-axes
    (AXES_CLIENT_IP_CALLABLE) usam o mesmo valor.
    """
    if request is None:
        return None

    ip_borda = request.META.get('HTTP_CF_CONNECTING_IP')
    if ip_borda:
        return ip_borda.strip()

    return request.META.get('REMOTE_ADDR')