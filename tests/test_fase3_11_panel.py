"""Pruebas de la Fase 3.11: identidad del panel y acceso directo del staff.

Los cambios solo visuales (colores, tipografía) se verifican a mano.
"""


def _login(cliente, correo="admin_test@quero.pe"):
    return cliente.post("/auth/login", data={"correo": correo, "password": "clave123"})


def test_login_lleva_directo_al_panel_del_staff(cliente, usuario_prueba):
    """Al iniciar sesión ya no se pasa por la portada pública ni por su barra superior."""
    resp = _login(cliente)
    assert resp.status_code == 302
    assert "/staff/reservas" in resp.headers["Location"]


def test_menu_del_staff_sin_carta_publica(cliente, usuario_prueba):
    """El panel del staff ya no ofrece la carta pública; sí la gestión de platos."""
    _login(cliente)
    resp = cliente.get("/staff/reservas")
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Platos y precios" in html
    assert 'href="/carta"' not in html
