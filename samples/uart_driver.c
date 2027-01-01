/**
 * @file uart_driver.c
 * @brief Legacy bare-metal STM32F401 UART1 driver using raw volatile MMIO pointers.
 *
 * Target: ARM Cortex-M4 (STM32F401RE)
 * Peripherals touched:
 *   - GPIOA  (0x40020000): PA9 (TX), PA10 (RX) alternate function AF7
 *   - USART1 (0x40011000): 115200 baud, 8N1 polling TX/RX
 *   - SPI1   (0x40013000): status helper check (shared bus guard)
 *   - TIM2   (0x40000000): millisecond timeout counter
 */

#include <stdint.h>
#include <stddef.h>

/* Base peripheral addresses (STM32F401 memory map) */
#define TIM2_BASE       0x40000000UL
#define USART1_BASE     0x40011000UL
#define SPI1_BASE       0x40013000UL
#define GPIOA_BASE      0x40020000UL

/* GPIOA register pointers */
#define GPIOA_MODER     (*(volatile uint32_t *)(GPIOA_BASE + 0x00UL))
#define GPIOA_OSPEEDR   (*(volatile uint32_t *)(GPIOA_BASE + 0x08UL))
#define GPIOA_ODR       (*(volatile uint32_t *)(GPIOA_BASE + 0x14UL))
#define GPIOA_AFRH      (*(volatile uint32_t *)(GPIOA_BASE + 0x24UL))

/* USART1 register pointers */
#define USART1_SR       (*(volatile uint32_t *)(USART1_BASE + 0x00UL))
#define USART1_DR       (*(volatile uint32_t *)(USART1_BASE + 0x04UL))
#define USART1_BRR      (*(volatile uint32_t *)(USART1_BASE + 0x08UL))
#define USART1_CR1      (*(volatile uint32_t *)(USART1_BASE + 0x0CUL))
#define USART1_CR2      (*(volatile uint32_t *)(USART1_BASE + 0x10UL))

/* SPI1 register pointers */
#define SPI1_CR1        (*(volatile uint32_t *)(SPI1_BASE + 0x00UL))
#define SPI1_SR         (*(volatile uint32_t *)(SPI1_BASE + 0x08UL))

/* TIM2 register pointers */
#define TIM2_CR1        (*(volatile uint32_t *)(TIM2_BASE + 0x00UL))
#define TIM2_SR         (*(volatile uint32_t *)(TIM2_BASE + 0x10UL))
#define TIM2_CNT        (*(volatile uint32_t *)(TIM2_BASE + 0x24UL))
#define TIM2_ARR        (*(volatile uint32_t *)(TIM2_BASE + 0x2CUL))

/* Bit masks */
#define USART_SR_TXE    (1UL << 7)
#define USART_SR_TC     (1UL << 6)
#define USART_SR_RXNE   (1UL << 5)
#define USART_CR1_UE    (1UL << 13)
#define USART_CR1_TE    (1UL << 3)
#define USART_CR1_RE    (1UL << 2)
#define SPI_SR_BSY      (1UL << 7)
#define TIM_CR1_CEN     (1UL << 0)

/**
 * Configure PA9 (TX) and PA10 (RX) as Alternate Function AF7 for USART1.
 */
void gpio_uart_pins_init(void) {
    /* Clear and set MODER bits for PA9 (bits 19:18) and PA10 (bits 21:20) to 0b10 (AF) */
    uint32_t moder = GPIOA_MODER;
    moder &= ~((3UL << 18) | (3UL << 20));
    moder |= (2UL << 18) | (2UL << 20);
    GPIOA_MODER = moder;

    /* High output speed on PA9 and PA10 */
    uint32_t ospeed = GPIOA_OSPEEDR;
    ospeed |= (2UL << 18) | (2UL << 20);
    GPIOA_OSPEEDR = ospeed;

    /* Select AF7 (USART1) in AFRH for PA9 (bits 7:4) and PA10 (bits 11:8) */
    uint32_t afrh = GPIOA_AFRH;
    afrh &= ~((0xFUL << 4) | (0xFUL << 8));
    afrh |= (7UL << 4) | (7UL << 8);
    GPIOA_AFRH = afrh;
}

/**
 * Initialize TIM2 as a simple free-running polling timeout counter.
 */
void timer2_init(uint32_t auto_reload) {
    TIM2_ARR = auto_reload;
    TIM2_CNT = 0UL;
    TIM2_SR = 0UL;
    TIM2_CR1 |= TIM_CR1_CEN;
}

/**
 * Initialize USART1 for 8N1 polling communication at the provided baud divisor.
 */
int uart1_init(uint32_t brr_value) {
    if (brr_value == 0UL) {
        return -1;
    }

    gpio_uart_pins_init();
    timer2_init(0x0000FFFFUL);

    /* Ensure USART1 is disabled while configuring */
    USART1_CR1 = 0UL;
    USART1_CR2 = 0UL;

    /* Set baud rate register (e.g., 16 MHz / 115200 ~= 0x8B) */
    USART1_BRR = brr_value;

    /* Enable transmitter, receiver, and USART1 peripheral */
    USART1_CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE;

    /* Indicate driver initialization complete on PA5 status pin */
    GPIOA_ODR |= (1UL << 5);
    return 0;
}

/**
 * Check whether SPI1 bus is idle before emitting diagnostic frames.
 */
int spi1_is_idle(void) {
    uint32_t sr = SPI1_SR;
    (void)SPI1_CR1;
    return ((sr & SPI_SR_BSY) == 0UL) ? 1 : 0;
}

/**
 * Poll-transmit a single byte over USART1 with a TIM2-bounded timeout.
 */
int uart1_write_byte(uint8_t byte, uint32_t timeout_ticks) {
    uint32_t start = TIM2_CNT;
    while ((USART1_SR & USART_SR_TXE) == 0UL) {
        if ((TIM2_CNT - start) > timeout_ticks) {
            return -2; /* timeout */
        }
    }

    USART1_DR = (uint32_t)(byte & 0xFFU);
    return 0;
}

/**
 * Transmit a null-terminated string buffer using polling TX.
 */
int uart1_write_str(const char *msg, uint32_t timeout_ticks) {
    if (msg == NULL) {
        return -1;
    }

    volatile uint32_t *dr_ptr = (volatile uint32_t *)(USART1_BASE + 0x04UL);
    const char *cursor = msg;
    while (*cursor != '\0') {
        int rc = uart1_write_byte((uint8_t)(*cursor), timeout_ticks);
        if (rc != 0) {
            return rc;
        }
        (void)dr_ptr;
        cursor++;
    }

    while ((USART1_SR & USART_SR_TC) == 0UL) {
        /* wait for transmission complete */
    }
    return 0;
}

/**
 * Poll-receive a single byte from USART1.
 */
int uart1_read_byte(uint8_t *out, uint32_t timeout_ticks) {
    if (out == NULL) {
        return -1;
    }

    uint32_t start = TIM2_CNT;
    while ((USART1_SR & USART_SR_RXNE) == 0UL) {
        if ((TIM2_CNT - start) > timeout_ticks) {
            return -2;
        }
    }

    *out = (uint8_t)(USART1_DR & 0xFFUL);
    return 0;
}
