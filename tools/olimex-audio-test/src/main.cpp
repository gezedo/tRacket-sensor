/* olimex-audio-test - raw microphone streaming for bench testing
 *
 * Streams unfiltered 48 kHz mono PCM16 samples from an SPH0645
 * breakout over the native USB port, starting immediately at boot.
 * Independent from the noisemeter firmware on purpose.
 *
 * Wiring (six consecutive header pins on the Olimex
 * ESP32-S3-DevKit-LiPo): SEL GPIO7, LRCL GPIO15, DOUT GPIO16,
 * BCLK GPIO17, GND GPIO18 (wired to GND), 3V GPIO8 (wired to
 * +3.3V). GPIO18 and GPIO8 sit on power rails: they must always
 * stay high-impedance inputs, never outputs.
 */
#include <Arduino.h>
#include <HWCDC.h>
#include <driver/i2s_std.h>

static constexpr auto SAMPLE_RATE = 48000u;
static constexpr auto MIC_BITS = 18u; /* valid bits from the SPH0645 */
static constexpr auto BLOCK_SAMPLES = SAMPLE_RATE / 16u;

static i2s_chan_handle_t rx_chan;

void setup()
{
    pinMode(GPIO_NUM_7, OUTPUT);
    digitalWrite(GPIO_NUM_7, LOW); /* SEL low: left channel */
    pinMode(GPIO_NUM_18, INPUT);   /* wired to GND: never output */
    pinMode(GPIO_NUM_8, INPUT);    /* wired to +3.3V: never output */

    i2s_chan_config_t chan_cfg = {
        .id = I2S_NUM_0,
        .role = I2S_ROLE_MASTER,
        .dma_desc_num = 15,
        .dma_frame_num = 400,
        .auto_clear_after_cb = false,
        .auto_clear_before_cb = false,
        .allow_pd = false,
        .intr_priority = 0,
    };
    ESP_ERROR_CHECK(i2s_new_channel(&chan_cfg, nullptr, &rx_chan));

    i2s_std_config_t std_cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
        .slot_cfg = I2S_STD_MSB_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = GPIO_NUM_17,
            .ws = GPIO_NUM_15,
            .dout = I2S_GPIO_UNUSED,
            .din = GPIO_NUM_16,
            .invert_flags = {
                .mclk_inv = false,
                .bclk_inv = false,
                .ws_inv = false,
            },
        },
    };
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(rx_chan, &std_cfg));
    ESP_ERROR_CHECK(i2s_channel_enable(rx_chan));

    HWCDCSerial.begin(115200);
    /* Marker line: 22 chars + CRLF from println = 24 bytes, an even
     * count, so a player reading the port directly stays aligned on
     * PCM16 samples after hearing the marker as a short click.
     * Keep the length even if this text ever changes. */
    HWCDCSerial.println("AUDIO-START 48000 16 1");
}

void loop()
{
    static int32_t raw[BLOCK_SAMPLES * 2];
    static int16_t pcm[BLOCK_SAMPLES];
    size_t bread = 0;

    i2s_channel_read(rx_chan, raw, sizeof(raw), &bread, portMAX_DELAY);
    const auto n = bread / sizeof(int32_t) / 2;
    for (size_t i = 0; i < n; i++) {
        const auto conv = raw[i * 2] >> (32 - MIC_BITS);
        pcm[i] = (int16_t)(conv >> (MIC_BITS - 16));
    }
    /* Can block if the host reads too slowly; the I2S DMA then
     * drops samples. Acceptable for a bench test. */
    HWCDCSerial.write(reinterpret_cast<const uint8_t *>(pcm),
                      n * sizeof(int16_t));
}
