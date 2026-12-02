package com.mementos.mobile.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val BrandPink = Color(0xFFD94F83)
val BrandPinkDark = Color(0xFFB23A6A)
val BrandCream = Color(0xFFFFF8F2)
val BrandInk = Color(0xFF2A1F24)
val BrandMuted = Color(0xFF7A6A70)
val BrandLilac = Color(0xFF8E6BB5)
val BrandAmber = Color(0xFFF0A93B)
val BrandGreen = Color(0xFF4C9A76)

private val LightScheme = lightColorScheme(
    primary = BrandPink,
    onPrimary = Color.White,
    primaryContainer = Color(0xFFFFD9E6),
    onPrimaryContainer = Color(0xFF3D0A20),
    secondary = BrandLilac,
    onSecondary = Color.White,
    tertiary = BrandAmber,
    background = BrandCream,
    onBackground = BrandInk,
    surface = Color.White,
    onSurface = BrandInk,
    surfaceVariant = Color(0xFFF3E7EA),
    onSurfaceVariant = BrandMuted,
    outline = Color(0xFFD8C5CB),
    error = Color(0xFFB3261E),
)

private val DarkScheme = darkColorScheme(
    primary = Color(0xFFFFA9C6),
    onPrimary = Color(0xFF4A1026),
    primaryContainer = Color(0xFF6B1E3C),
    onPrimaryContainer = Color(0xFFFFD9E6),
    secondary = Color(0xFFCEB6E8),
    onSecondary = Color(0xFF2D1745),
    tertiary = Color(0xFFFFCE7A),
    background = Color(0xFF171114),
    onBackground = Color(0xFFF5E7EB),
    surface = Color(0xFF21191C),
    onSurface = Color(0xFFF5E7EB),
    surfaceVariant = Color(0xFF3A2C31),
    onSurfaceVariant = Color(0xFFD8C5CB),
    outline = Color(0xFF6A565D),
    error = Color(0xFFF2B8B5),
)

@Composable
fun MeMenTosTheme(darkTheme: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkScheme else LightScheme,
        content = content,
    )
}
