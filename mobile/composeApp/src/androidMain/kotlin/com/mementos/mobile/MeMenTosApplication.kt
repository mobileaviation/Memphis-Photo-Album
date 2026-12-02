package com.mementos.mobile

import android.app.Application

class MeMenTosApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        instance = this
    }

    companion object {
        lateinit var instance: MeMenTosApplication
            private set
    }
}
