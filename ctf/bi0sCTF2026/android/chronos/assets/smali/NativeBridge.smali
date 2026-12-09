.class public final Lcom/example/chronos/NativeBridge;
.super Ljava/lang/Object;
.source "NativeBridge.java"


# direct methods
.method static constructor <clinit>()V
    .registers 1

    .line 4
    const-string v0, "chronos"

    invoke-static {v0}, Ljava/lang/System;->loadLibrary(Ljava/lang/String;)V

    return-void
.end method

.method private constructor <init>()V
    .registers 1

    .line 5
    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method public static native deriveMaterial([B)[B
.end method

.method public static native runVm([B[B[B[B)[B
.end method
