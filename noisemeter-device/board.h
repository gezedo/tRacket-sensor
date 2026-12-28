/// @file
/// @brief Pre-defined hardware configurations
///
/// Each supported board must have a defined section here to specify the
/// hardware pins and peripherals being used. Selecting a board for
/// compilation is done through PlatformIO.
/* noisemeter-device - Firmware for CivicTechTO's Noisemeter Device
 * Copyright (C) 2024  Clyne Sullivan, Nick Barnard
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */
#ifndef BOARD_H
#define BOARD_H

#undef SERIAL

#if defined(BOARD_REV4)

/** Pin number for the board's LED. */
#define PIN_LED1    GPIO_NUM_17
/** Pin number for the board's factory reset button. */
#define PIN_BUTTON  GPIO_NUM_15
/** Pin number for the microphone's clock pin. */
#define I2S_SCK     GPIO_NUM_5
/** Pin number for the microphone's data out pin. */
#define I2S_SD      GPIO_NUM_6

/** I2S peripheral instance to be used. */
#define I2S_PORT    I2S_NUM_0
/** Channel format for the incoming microphone data.
 * There is only one microphone, so this must be either only left or right. */
#define I2S_FORMAT  I2S_CHANNEL_FMT_ONLY_LEFT

/** Serial instance to use for logging output. */
#define SERIAL      USBSerial

#define USE_MIC_IM64D130A

#include <HWCDC.h>
extern HWCDC USBSerial;

#elif defined(BOARD_REV123)

#define PIN_LED1    GPIO_NUM_0
#define PIN_BUTTON  GPIO_NUM_1
#define I2S_WS      GPIO_NUM_4
#define I2S_SCK     GPIO_NUM_5
#define I2S_SD      GPIO_NUM_6
#define I2S_PORT    I2S_NUM_0
#define I2S_FORMAT  I2S_CHANNEL_FMT_ONLY_LEFT
#define SERIAL      USBSerial

#define USE_MIC_SPH0645

#include <HWCDC.h>
extern HWCDC USBSerial;

#elif defined(BOARD_OLIMEX_S3)

/* Olimex ESP32-S3-DevKit-LiPo with Adafruit SPH0645 breakout.
 * The breakout's six pins land on six consecutive header pins:
 * SEL GPIO7, LRCL/WS GPIO15, DOUT GPIO16, BCLK GPIO17,
 * GND GPIO18, 3V GPIO8. The breakout GND and 3V pins are wired to
 * board GND and +3.3V respectively, so GPIO18 and GPIO8 sit on
 * those rails: they must always stay high-impedance inputs, never
 * outputs, or they short the rail through the output transistor.
 * SEL is driven low for the left channel.
 * Avoid GPIO0 (button/strapping, used as button here),
 * GPIO5 (external power detect), GPIO6 (battery ADC), GPIO38 (LED),
 * GPIO47/48 (pUEXT I2C) and GPIO33-37 (octal PSRAM). */
#define PIN_LED1    GPIO_NUM_38
#define PIN_BUTTON  GPIO_NUM_0
#define PIN_MIC_SEL GPIO_NUM_7
#define PIN_MIC_GND GPIO_NUM_18 /* wired to GND: input only, never output */
#define PIN_MIC_3V3 GPIO_NUM_8  /* wired to +3.3V: input only, never output */
#define I2S_WS      GPIO_NUM_15
#define I2S_SCK     GPIO_NUM_17
#define I2S_SD      GPIO_NUM_16
#define I2S_PORT    I2S_NUM_0
#define I2S_FORMAT  I2S_CHANNEL_FMT_ONLY_LEFT
/* Native USB-C port (USB Serial/JTAG). The Arduino core names this
 * object HWCDCSerial and only defines it with ARDUINO_USB_MODE=1 and
 * ARDUINO_USB_CDC_ON_BOOT=1, both set for the olimex-s3 environment. */
#define SERIAL      HWCDCSerial

#define USE_MIC_SPH0645

#include <HWCDC.h>

#elif defined(BOARD_BREADBOARD)

#define PIN_LED1    GPIO_NUM_36 // random choice
#define PIN_LED2    GPIO_NUM_39 // random choice
#define PIN_BUTTON  GPIO_NUM_5
#define I2S_WS      GPIO_NUM_18
#define I2S_SCK     GPIO_NUM_23
#define I2S_SD      GPIO_NUM_19
#define I2S_PORT    I2S_NUM_0
#define I2S_FORMAT  I2S_CHANNEL_FMT_ONLY_RIGHT
#define SERIAL      Serial

#define USE_MIC_SPH0645

#else
#error "Please select a board from the list in board.h!"
#endif

#endif // BOARD_H

