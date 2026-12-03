CARACTERES_VISIBLES_TARJETA_FINAL: int = 4  # Límite Control A.8.11

class PagoReserva(models.Model):
    """Almacena comprobante enmascarado cumpliendo ISO 27001 A.8.11 y PCI-DSS."""
    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    tarjeta_enmascarada = models.CharField(max_length=19)  # Formato: ****-****-****-1234
    token_pasarela = models.CharField(max_length=64)       # Token de referencia externo
    fecha_transaccion = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def enmascarar_tarjeta(numero_tarjeta: str) -> str:
        """Oculta dígitos sensibles conservando solo los últimos 4 caracteres."""
        limpio = numero_tarjeta.replace(" ", "").replace("-", "")
        ultimos = limpio[-CARACTERES_VISIBLES_TARJETA_FINAL:]
        return f"****-****-****-{ultimos}" 
