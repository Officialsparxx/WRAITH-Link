idf_component_register(SRCS "main.c" PRIV_REQUIRES bootloader_support esp_driver_gpio esp_driver_uart esp_hw_support esp_rom hal)
if(WRAITH_BENCH_VBAT)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE WL_BENCH_VBAT=1)
endif()
