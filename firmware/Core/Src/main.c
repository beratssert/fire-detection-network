/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <stdio.h>
#include "airtime/airtime.h"
#include "gateway/gateway.h"
#include "radio/radio.h"
#include "subghz_radio.h"
#if FIRMWARE_ROLE_NODE
#include "node/node.h"
#include "sensors/sensors.h"
#endif
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */
/* Git commit of this firmware, set by firmware/CMakeLists.txt; sent in the start line (docs/serial-protocol.md). */
#ifndef FIRMWARE_VERSION
#define FIRMWARE_VERSION "unknown"
#endif

/* Half period of the red LED (PB5), in ms: shows that the firmware runs. */
#define LED_BLINK_HALF_PERIOD_MS 500U

/* Longest time to wait for the UART to send one line, in ms. */
#define UART_TX_TIMEOUT_MS 100U

#if FIRMWARE_ROLE_NODE
/* Node id of this board, set by firmware/CMakeLists.txt (NODE_ID). */
#ifndef NODE_ID
#define NODE_ID 1U
#endif

/* Longest wait for TxDone, in ms (airtime of a 20-byte frame with the settings of D13: about 57 ms). */
#define NODE_TX_TIMEOUT_MS 1000U
#endif
/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
SUBGHZ_HandleTypeDef hsubghz;

UART_HandleTypeDef huart1;

/* USER CODE BEGIN PV */
static char serial_line[GATEWAY_LINE_MAX];
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_SUBGHZ_Init(void);
static void MX_USART1_UART_Init(void);
/* USER CODE BEGIN PFP */

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */
/*
 * Sends the first len characters of serial_line over USB serial. snprintf returns the length the line would have had,
 * so a line that did not fit (len >= sizeof serial_line) is not sent; neither is an empty one.
 */
static void send_serial_line(int len)
{
  if ((len > 0) && ((size_t)len < sizeof serial_line))
  {
    (void)HAL_UART_Transmit(&huart1, (const uint8_t *)serial_line, (uint16_t)len, UART_TX_TIMEOUT_MS);
  }
}

#if FIRMWARE_ROLE_NODE
/*
 * Simulated readings of the bench node: the five samples of sensor_sim_init_default() (lib/sensors) and one more
 * normal sample. With five samples the gas resistance, taken every NODE_GAS_INTERVAL_S = 5 steps, would always come
 * from the first, normal sample; with six it comes from each sample in turn, so the gas alarm is sent too (30-minute
 * cycle).
 */
static const sensor_reading_t node_bench_samples[] = {
    {.temperature_c_x100 = 2740, .humidity_rh_x100 = 4500U, .gas_resistance_ohm = 100000U, .battery_mv = 3300U},
    {.temperature_c_x100 = 2741, .humidity_rh_x100 = 4490U, .gas_resistance_ohm = 12000U, .battery_mv = 3298U},
    {.temperature_c_x100 = 6000, .humidity_rh_x100 = 3500U, .gas_resistance_ohm = 95000U, .battery_mv = 3295U},
    {.temperature_c_x100 = 3800, .humidity_rh_x100 = 1500U, .gas_resistance_ohm = 90000U, .battery_mv = 3292U},
    {.temperature_c_x100 = 6500, .humidity_rh_x100 = 1200U, .gas_resistance_ohm = 8000U, .battery_mv = 3290U},
    {.temperature_c_x100 = 2740, .humidity_rh_x100 = 4500U, .gas_resistance_ohm = 100000U, .battery_mv = 3300U},
};
#endif

/*
 * Airtime check (#21), not for merging: sends AIRTIME_CHECK_FRAMES frames of each length, alternating, and prints the
 * time from Set_Tx to TxDone of each one. The start-up of the radio is in every time, so the result is the difference
 * of the two means. Runs once per start-up.
 */
#define AIRTIME_CHECK_FRAMES 20U
#define AIRTIME_CHECK_PAUSE_MS 1000U
#define AIRTIME_CHECK_TX_TIMEOUT_MS 1000U

static void airtime_check(void)
{
  static const uint8_t lengths[2] = {20U, 60U};
  static const uint8_t payload[60] = {0U};
  lora_params_t params = lora_params_d13();
  uint32_t sum_cycles[2] = {0U, 0U};
  uint32_t cycles_per_us = SystemCoreClock / 1000000U;
  bool ok = true;

  /* Cycle counter of the processor. */
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
  DWT->CYCCNT = 0U;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

  HAL_Delay(3000U); /* time to open the serial port */
  send_serial_line(snprintf(serial_line, sizeof serial_line, "# start airtime-check fw=%s clock_hz=%lu\n",
                            FIRMWARE_VERSION, (unsigned long)SystemCoreClock));
  for (uint32_t i = 0U; ok && (i < AIRTIME_CHECK_FRAMES); i++)
  {
    for (uint32_t k = 0U; ok && (k < 2U); k++)
    {
      HAL_Delay(AIRTIME_CHECK_PAUSE_MS);
      ok = (subghz_radio_init(&hsubghz, &params, lengths[k]) == SUBGHZ_RADIO_OK) &&
           (subghz_radio_transmit(&hsubghz, payload, lengths[k], AIRTIME_CHECK_TX_TIMEOUT_MS, NULL) == SUBGHZ_RADIO_OK);
      if (ok)
      {
        sum_cycles[k] += subghz_radio_tx_cycles;
        send_serial_line(snprintf(serial_line, sizeof serial_line, "n=%lu len=%u cycles=%lu us=%lu\n",
                                  (unsigned long)(i + 1U), (unsigned int)lengths[k],
                                  (unsigned long)subghz_radio_tx_cycles,
                                  (unsigned long)(subghz_radio_tx_cycles / cycles_per_us)));
      }
    }
  }
  if (ok)
  {
    uint32_t mean_us[2];
    for (uint32_t k = 0U; k < 2U; k++)
    {
      mean_us[k] = sum_cycles[k] / (AIRTIME_CHECK_FRAMES * cycles_per_us);
    }
    send_serial_line(snprintf(serial_line, sizeof serial_line,
                              "# result mean20_us=%lu mean60_us=%lu difference_us=%lu calculated_us=%lu\n",
                              (unsigned long)mean_us[0], (unsigned long)mean_us[1],
                              (unsigned long)(mean_us[1] - mean_us[0]),
                              (unsigned long)(airtime_us(&params, lengths[1]) - airtime_us(&params, lengths[0]))));
  }
  else
  {
    send_serial_line(snprintf(serial_line, sizeof serial_line, "# error radio, no result\n"));
  }
  while (1)
  {
    HAL_GPIO_TogglePin(LED_RED_GPIO_Port, LED_RED_Pin); /* finished */
    HAL_Delay(100U);
  }
}

/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_SUBGHZ_Init();
  MX_USART1_UART_Init();
  /* USER CODE BEGIN 2 */
  airtime_check(); /* #21: does not return */
#if FIRMWARE_ROLE_NODE
  /* Node (#18): the node loop of lib/node with the simulated sensor source of lib/sensors, sending over the radio. */
  lora_params_t radio_params = lora_params_d13();
  subghz_radio_status_t radio_status = subghz_radio_init(&hsubghz, &radio_params, (uint8_t)FRAME_LEN_NO_TAG);
  int diag_len = snprintf(serial_line, sizeof serial_line, "# start role=node id=%u fw=%s radio=%s\n", (unsigned int)NODE_ID,
                          FIRMWARE_VERSION, (radio_status == SUBGHZ_RADIO_OK) ? "ok" : "error");
  send_serial_line(diag_len);
  node_config_t node_config = node_config_default((uint16_t)NODE_ID);
  static node_t node;
  bool node_ok = node_init(&node, &node_config);
  static sensor_sim_t sensor_sim;
  (void)sensor_sim_init(&sensor_sim, node_bench_samples, sizeof node_bench_samples / sizeof node_bench_samples[0]);
  sensor_source_t sensor_source = sensor_sim_as_source(&sensor_sim);
  uint32_t next_sample_ms = HAL_GetTick();
#else
  /* Gateway: continuous reception with the settings of D13, frames of up to GATEWAY_FRAME_MAX bytes. */
  lora_params_t radio_params = lora_params_d13();
  subghz_radio_status_t radio_status = subghz_radio_init(&hsubghz, &radio_params, (uint8_t)GATEWAY_FRAME_MAX);
  if (radio_status == SUBGHZ_RADIO_OK)
  {
    radio_status = subghz_radio_start_rx(&hsubghz);
  }
  static uint8_t rx_frame[GATEWAY_FRAME_MAX];
  /* Start line "# start role=gateway fw=<hash>" over USB serial (USART1, 115200 8N1). */
  send_serial_line((int)gateway_line_start(serial_line, sizeof serial_line, FIRMWARE_VERSION));
  /* A radio that could not be set up is reported once, after the start line; the gateway then receives nothing. */
  if (radio_status != SUBGHZ_RADIO_OK)
  {
    send_serial_line((int)gateway_line_radio_error(serial_line, sizeof serial_line));
  }
#endif
  uint32_t next_led_ms = HAL_GetTick();
  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
#if FIRMWARE_ROLE_NODE
    /* One step of the node loop every NODE_SAMPLE_INTERVAL_S; time since start-up from the SysTick (M1). */
    if (node_ok && (radio_status == SUBGHZ_RADIO_OK) && ((int32_t)(HAL_GetTick() - next_sample_ms) >= 0))
    {
      next_sample_ms += NODE_SAMPLE_INTERVAL_S * 1000U;
      sensor_reading_t reading;
      if (sensor_read(&sensor_source, &reading) == SENSOR_OK)
      {
        static uint8_t frames[NODE_FRAMES_PER_STEP_MAX][FRAME_LEN_NO_TAG];
        size_t n = node_step(&node, HAL_GetTick() / 1000U, &reading, frames, NODE_FRAMES_PER_STEP_MAX);
        for (size_t i = 0U; i < n; i++)
        {
          uint16_t irq = 0U;
          subghz_radio_status_t tx = subghz_radio_transmit(&hsubghz, frames[i], (uint8_t)FRAME_LEN_NO_TAG,
                                                           NODE_TX_TIMEOUT_MS, &irq);
          /* Diagnostic line for the bench: counter (bytes 4-7, little endian), message type and alarm flags. */
          uint32_t counter = (uint32_t)frames[i][4] | ((uint32_t)frames[i][5] << 8) | ((uint32_t)frames[i][6] << 16) |
                             ((uint32_t)frames[i][7] << 24);
          static const char *const tx_names[] = {"ok", "error", "timeout"};
          diag_len = snprintf(serial_line, sizeof serial_line, "# tx counter=%lu type=%s flags=0x%02x status=%s\n",
                              (unsigned long)counter, (frames[i][8] == FRAME_MSG_ALARM) ? "alarm" : "heartbeat",
                              (unsigned int)frames[i][9], tx_names[tx]);
          send_serial_line(diag_len);
          (void)irq;
        }
      }
    }
#else
    if (radio_status == SUBGHZ_RADIO_OK)
    {
      uint8_t rx_len = 0U;
      uint8_t rssi_pkt = 0U;
      uint8_t snr_pkt = 0U;
      subghz_rx_result_t rx = subghz_radio_poll_rx(&hsubghz, rx_frame, (uint8_t)sizeof rx_frame, &rx_len, &rssi_pkt,
                                                   &snr_pkt);
      size_t out_len = 0U;
      if (rx == SUBGHZ_RX_ERROR)
      {
        /*
         * The radio stopped answering (the HAL keeps its error until HAL_SUBGHZ_Init()): report it once and stop
         * polling, so that a run shows a radio failure instead of lost frames. No automatic recovery in M1.
         */
        radio_status = SUBGHZ_RADIO_ERROR;
        out_len = gateway_line_radio_error(serial_line, sizeof serial_line);
      }
      else if (rx == SUBGHZ_RX_FRAME)
      {
        out_len = gateway_line_frame(serial_line, sizeof serial_line, radio_rssi_half_db(rssi_pkt),
                                     radio_snr_quarter_db(snr_pkt), GATEWAY_AUTH_NONE, rx_frame, rx_len);
      }
      else if (rx == SUBGHZ_RX_CRC_ERROR)
      {
        out_len = gateway_line_crc_error(serial_line, sizeof serial_line, radio_rssi_half_db(rssi_pkt),
                                         radio_snr_quarter_db(snr_pkt));
      }
      send_serial_line((int)out_len);
    }
#endif
    /* Red LED: blinks while the firmware runs. */
    if ((int32_t)(HAL_GetTick() - next_led_ms) >= 0)
    {
      next_led_ms += LED_BLINK_HALF_PERIOD_MS;
      HAL_GPIO_TogglePin(LED_RED_GPIO_Port, LED_RED_Pin);
    }
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE2);

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_MSI;
  RCC_OscInitStruct.MSIState = RCC_MSI_ON;
  RCC_OscInitStruct.MSICalibrationValue = RCC_MSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.MSIClockRange = RCC_MSIRANGE_6;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure the SYSCLKSource, HCLK, PCLK1 and PCLK2 clocks dividers
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK3|RCC_CLOCKTYPE_HCLK
                              |RCC_CLOCKTYPE_SYSCLK|RCC_CLOCKTYPE_PCLK1
                              |RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_MSI;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.AHBCLK3Divider = RCC_SYSCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_0) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief SUBGHZ Initialization Function
  * @param None
  * @retval None
  */
static void MX_SUBGHZ_Init(void)
{

  /* USER CODE BEGIN SUBGHZ_Init 0 */

  /* USER CODE END SUBGHZ_Init 0 */

  /* USER CODE BEGIN SUBGHZ_Init 1 */

  /* USER CODE END SUBGHZ_Init 1 */
  hsubghz.Init.BaudratePrescaler = SUBGHZSPI_BAUDRATEPRESCALER_8;
  if (HAL_SUBGHZ_Init(&hsubghz) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN SUBGHZ_Init 2 */

  /* USER CODE END SUBGHZ_Init 2 */

}

/**
  * @brief USART1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART1_UART_Init(void)
{

  /* USER CODE BEGIN USART1_Init 0 */

  /* USER CODE END USART1_Init 0 */

  /* USER CODE BEGIN USART1_Init 1 */

  /* USER CODE END USART1_Init 1 */
  huart1.Instance = USART1;
  huart1.Init.BaudRate = 115200;
  huart1.Init.WordLength = UART_WORDLENGTH_8B;
  huart1.Init.StopBits = UART_STOPBITS_1;
  huart1.Init.Parity = UART_PARITY_NONE;
  huart1.Init.Mode = UART_MODE_TX_RX;
  huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart1.Init.OverSampling = UART_OVERSAMPLING_16;
  huart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  huart1.Init.ClockPrescaler = UART_PRESCALER_DIV1;
  huart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&huart1) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_SetTxFifoThreshold(&huart1, UART_TXFIFO_THRESHOLD_1_8) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_SetRxFifoThreshold(&huart1, UART_RXFIFO_THRESHOLD_1_8) != HAL_OK)
  {
    Error_Handler();
  }
  if (HAL_UARTEx_DisableFifoMode(&huart1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART1_Init 2 */

  /* USER CODE END USART1_Init 2 */

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */

  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(LED_RED_GPIO_Port, LED_RED_Pin, GPIO_PIN_SET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOA, RF_CTRL1_Pin|RF_CTRL2_Pin, GPIO_PIN_RESET);

  /*Configure GPIO pin : LED_RED_Pin */
  GPIO_InitStruct.Pin = LED_RED_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LED_RED_GPIO_Port, &GPIO_InitStruct);

  /*Configure GPIO pins : RF_CTRL1_Pin RF_CTRL2_Pin */
  GPIO_InitStruct.Pin = RF_CTRL1_Pin|RF_CTRL2_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */

  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
