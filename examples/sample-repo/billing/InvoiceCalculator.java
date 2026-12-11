package billing;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.List;

/** Computes invoice totals with per-line discounts and VAT. */
public class InvoiceCalculator {

    public record Line(String description, BigDecimal unitPrice, int quantity, BigDecimal discount) {}

    private final BigDecimal vatRate;

    public InvoiceCalculator(BigDecimal vatRate) {
        if (vatRate.signum() < 0) {
            throw new IllegalArgumentException("VAT rate must not be negative");
        }
        this.vatRate = vatRate;
    }

    /** Sum of every line after its discount, before VAT. */
    public BigDecimal subtotal(List<Line> lines) {
        return lines.stream()
                .map(line -> line.unitPrice()
                        .multiply(BigDecimal.valueOf(line.quantity()))
                        .multiply(BigDecimal.ONE.subtract(line.discount())))
                .reduce(BigDecimal.ZERO, BigDecimal::add);
    }

    /** Grand total including VAT, rounded half-up to two decimals. */
    public BigDecimal total(List<Line> lines) {
        BigDecimal subtotal = subtotal(lines);
        return subtotal.add(subtotal.multiply(vatRate)).setScale(2, RoundingMode.HALF_UP);
    }
}
