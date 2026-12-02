package com.mementos.mobile.ui

import com.mementos.mobile.systemIsDutch

/** Tiny inline localisation helper: Dutch and English labels side by side. */
object L {
    var dutch: Boolean = systemIsDutch()

    fun t(nl: String, en: String): String = if (dutch) nl else en
}
