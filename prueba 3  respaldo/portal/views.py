import logging
import uuid
from datetime import datetime
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpRequest, HttpResponse
from django.contrib.auth.models import User
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_GET, require_http_methods
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_decode
from django.utils.encoding import force_str
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from .models import Cabaña, Reserva, PagoReserva

# Control A.8.15: Límites explícitos de Logging Seguro
MAX_LONGITUD_MENSAJE_LOG: int = 4096
logger = logging.getLogger("audit")

def registrar_log_seguro(usuario_id: str, accion: str) -> None:
    """Registra eventos sanitizando saltos de línea y truncando a 4KB (A.8.15)."""
    accion_sanada = accion.replace("\n", "").replace("\r", "")
    if len(accion_sanada) > MAX_LONGITUD_MENSAJE_LOG:
        accion_sanada = accion_sanada[:MAX_LONGITUD_MENSAJE_LOG] + "... [TRUNCATED]"
    logger.info("AUDIT | User: %s | Action: %s", usuario_id, accion_sanada)

@require_http_methods(["GET", "POST"])
def registro_cliente(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        email = request.POST.get('email', '').strip()
        if len(password) < 12:
            return render(request, 'portal/registro.html', {
                'error': 'La contraseña debe tener al menos 12 caracteres.'
            })
        if User.objects.filter(username=username).exists():
            return render(request, 'portal/registro.html', {
                'error': 'No es posible completar el registro con los datos ingresados.'
            })
        user = User.objects.create_user(username=username, password=password, email=email)
        login(request, user)
        registrar_log_seguro(str(user.id), "Registro exitoso de cliente")
        return redirect('dashboard')
    return render(request, 'portal/registro.html')

@require_http_methods(["GET", "POST"])
def login_cliente(request: HttpRequest) -> HttpResponse:
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            registrar_log_seguro(str(user.id), "Inicio de sesión exitoso")
            return redirect('dashboard')
        registrar_log_seguro("ANON", "Intento fallido de inicio de sesión")
        # Control A.8.12: Mensaje genérico (< 100 caracteres) sin reflejar input
        return render(request, 'portal/login.html', {
            'error': 'Credenciales inválidas. Verifique sus datos e intente nuevamente.'
        })
    return render(request, 'portal/login.html')

@login_required
@require_http_methods(["GET", "POST"])
def logout_cliente(request: HttpRequest) -> HttpResponse:
    registrar_log_seguro(str(request.user.id), "Cierre de sesión")
    logout(request)
    return redirect('login')

@login_required
@require_GET
def dashboard(request: HttpRequest) -> HttpResponse:
    """Control A.8.2: Filtra únicamente las reservas del usuario autenticado."""
    cabañas = Cabaña.objects.all()
    reservas = Reserva.objects.filter(usuario=request.user)
    return render(request, 'portal/dashboard.html', {'cabañas': cabañas, 'reservas': reservas})

@login_required
@require_http_methods(["GET", "POST"])
def crear_reserva(request: HttpRequest) -> HttpResponse:
    """Control A.8.28: Consulta 100% parametrizada mediante ORM de Django."""
    if request.method == 'POST':
        cabaña_id = request.POST.get('cabana_id')
        checkin_str = request.POST.get('checkin', '')
        checkout_str = request.POST.get('checkout', '')
        cabaña = get_object_or_404(Cabaña, id=cabaña_id)
        try:
            fecha_in = datetime.strptime(checkin_str, '%Y-%m-%d').date()
            fecha_out = datetime.strptime(checkout_str, '%Y-%m-%d').date()
            dias = (fecha_out - fecha_in).days
            if dias <= 0:
                raise ValidationError("Rango de fechas inválido.")
        except (ValueError, ValidationError):
            return render(request, 'portal/crear_reserva.html', {
                'cabañas': Cabaña.objects.all(),
                'error': 'Las fechas ingresadas no son válidas.'
            })
        reserva = Reserva.objects.create(
            usuario=request.user,
            cabaña=cabaña,
            fecha_checkin=fecha_in,
            fecha_checkout=fecha_out,
            total_pago=cabaña.precio_noche * Decimal(dias),
            pagado=False
        )
        registrar_log_seguro(str(request.user.id), f"Reserva creada ID={reserva.id}")
        return redirect('pago_reserva', reserva_id=reserva.id)
    return render(request, 'portal/crear_reserva.html', {'cabañas': Cabaña.objects.all()})

@login_required
@require_http_methods(["GET", "POST"])
def pago_reserva(request: HttpRequest, reserva_id: int) -> HttpResponse:
    """Control A.8.2 / A.8.11: Verifica propiedad y enmascara tarjeta."""
    reserva = get_object_or_404(Reserva, id=reserva_id, usuario=request.user)
    if request.method == 'POST':
        tarjeta = request.POST.get('tarjeta', '').strip()
        if len(tarjeta) < 13 or not tarjeta.isdigit():
            return render(request, 'portal/pago.html', {
                'reserva': reserva, 'error': 'Número de tarjeta inválido.'
            })
        try:
            PagoReserva.objects.create(
                reserva=reserva,
                monto=reserva.total_pago,
                tarjeta_enmascarada=PagoReserva.enmascarar_tarjeta(tarjeta),
                token_pasarela=f"tok_{uuid.uuid4().hex}"
            )
            reserva.pagado = True
            reserva.save()
            monto_calculado = reserva.total_pago * Decimal('1.0')
            registrar_log_seguro(str(request.user.id), f"Pago confirmado Reserva ID={reserva.id}")
            return render(request, 'portal/pago_exitoso.html', {
                'reserva': reserva, 'monto': monto_calculado
            })
        except DatabaseError as exc:
            logger.error("Fallo en pago Reserva ID=%s (%s)", reserva.id, type(exc).__name__)
            return render(request, 'portal/pago.html', {
                'reserva': reserva,
                'error': 'No fue posible procesar el pago. Intente nuevamente.'
            })
    return render(request, 'portal/pago.html', {'reserva': reserva})

@require_http_methods(["GET", "POST"])
def recuperar_password(request: HttpRequest) -> HttpResponse:
    """Control A.8.28: Validación criptográfica de token sin pickle."""
    if request.method == 'POST':
        uidb64 = request.POST.get('uid', '')
        token = request.POST.get('token', '')
        try:
            uid = force_str(urlsafe_base64_decode(uidb64))
            user = User.objects.get(pk=uid)
            if default_token_generator.check_token(user, token):
                registrar_log_seguro(str(user.id), "Token de recuperación validado")
                return HttpResponse("Token válido. Proceda a restablecer su contraseña.")
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            pass
        return render(request, '
