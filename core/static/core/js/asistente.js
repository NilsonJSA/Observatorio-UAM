// ==========================================
// ASISTENTE VIRTUAL NOVA - ASTROUAM
// ==========================================

(() => {
    "use strict";

    const raiz = document.getElementById("astro-chat");

    if (!raiz || raiz.dataset.iniciado === "1") {
        return;
    }

    raiz.dataset.iniciado = "1";

    const elemento = nombre =>
        document.getElementById(`astro-chat-${nombre}`);

    const abrir = elemento("abrir");
    const panel = elemento("panel");
    const mover = elemento("mover");
    const cerrar = elemento("cerrar");
    const restablecer = elemento("restablecer");
    const ampliar = elemento("ampliar");

    const titulo = elemento("titulo");
    const mensajes = elemento("mensajes");

    const formulario = elemento("form");
    const texto = elemento("texto");
    const enviar = elemento("enviar");
    const aviso = elemento("aviso-envio");

    const sugerencias = raiz.querySelectorAll(
        "[data-pregunta]"
    );

    let consultando = false;
    let controlador = null;

    // ==========================================
    // 1. CONTROL DE POSICION
    // ==========================================

    function ajustarPantalla() {
        const margen = 12;

        const ancho = window.visualViewport?.width
            || window.innerWidth;

        const alto = window.visualViewport?.height
            || window.innerHeight;

        raiz.style.setProperty(
            "--chat-ancho",
            `${Math.max(100, ancho - 24)}px`
        );

        raiz.style.setProperty(
            "--chat-alto",
            `${Math.max(100, alto - 24)}px`
        );
    }

    function colocar(x, y) {
        ajustarPantalla();

        const rect = raiz.getBoundingClientRect();
        const margen = 12;

        const ancho = window.innerWidth;
        const alto = window.innerHeight;

        const maxX = Math.max(
            margen,
            ancho - rect.width - margen
        );

        const maxY = Math.max(
            margen,
            alto - rect.height - margen
        );

        const nuevoX = Math.max(
            margen,
            Math.min(x, maxX)
        );

        const nuevoY = Math.max(
            margen,
            Math.min(y, maxY)
        );

        raiz.style.left = `${nuevoX}px`;
        raiz.style.top = `${nuevoY}px`;

        raiz.style.right = "auto";
        raiz.style.bottom = "auto";
    }

    function mantenerVisible() {
        const rect = raiz.getBoundingClientRect();

        colocar(rect.left, rect.top);
    }

    function volverEsquina() {
        ajustarPantalla();

        raiz.style.left = "auto";
        raiz.style.top = "auto";
        raiz.style.right = "16px";
        raiz.style.bottom = "16px";

        mantenerVisible();
    }

    // ==========================================
    // 2. ABRIR Y MINIMIZAR
    // ==========================================

    function mostrarPanel(abierto) {
        panel.hidden = !abierto;
        abrir.hidden = abierto;

        abrir.setAttribute(
            "aria-expanded",
            String(abierto)
        );

        mantenerVisible();

        if (abierto) {
            texto.focus();
        } else {
            abrir.focus();
        }
    }

    cerrar.addEventListener("click", () => {
        mostrarPanel(false);
    });

    restablecer.addEventListener("click", () => {
        volverEsquina();
    });

    // ==========================================
    // AMPLIAR Y RESTAURAR VENTANA
    // ==========================================

    ampliar.addEventListener("click", () => {
        const ampliado = panel.classList.toggle(
            "astro-chat-ampliado"
        );

        ampliar.textContent = ampliado ? "⤡" : "⤢";

        const descripcion = ampliado
            ? "Restaurar tamaño"
            : "Ampliar ventana";

        ampliar.setAttribute("aria-label", descripcion);
        ampliar.setAttribute("title", descripcion);

        ampliar.setAttribute(
            "aria-pressed",
            String(ampliado)
        );

        // Evita que el panel ampliado quede fuera de pantalla.
        mantenerVisible();
    });

    // Escape minimiza el chat.
    raiz.addEventListener("keydown", evento => {
        if (
            evento.key === "Escape" &&
            !panel.hidden
        ) {
            evento.preventDefault();
            mostrarPanel(false);
        }
    });

    // ==========================================
    // 3. MOVER LA BURBUJA Y LA VENTANA
    // ==========================================

    function hacerMovible(boton, abreChat = false) {
        let gesto = null;
        let evitarClick = false;

        boton.addEventListener("pointerdown", evento => {
            if (!evento.isPrimary || evento.button !== 0) {
                return;
            }

            evitarClick = false;

            const rect = raiz.getBoundingClientRect();

            gesto = {
                id: evento.pointerId,
                inicioX: evento.clientX,
                inicioY: evento.clientY,
                posicionX: rect.left,
                posicionY: rect.top,
                movido: false
            };

            boton.setPointerCapture(evento.pointerId);
        });

        boton.addEventListener("pointermove", evento => {
            if (
                !gesto ||
                gesto.id !== evento.pointerId
            ) {
                return;
            }

            const dx = evento.clientX - gesto.inicioX;
            const dy = evento.clientY - gesto.inicioY;

            if (Math.hypot(dx, dy) > 6) {
                gesto.movido = true;
            }

            if (gesto.movido) {
                colocar(
                    gesto.posicionX + dx,
                    gesto.posicionY + dy
                );
            }
        });

        boton.addEventListener("pointerup", evento => {
            if (
                !gesto ||
                gesto.id !== evento.pointerId
            ) {
                return;
            }

            evitarClick = gesto.movido;
            gesto = null;
        });

        boton.addEventListener("pointercancel", () => {
            gesto = null;
        });

        boton.addEventListener("click", evento => {
            if (evitarClick) {
                evento.preventDefault();
                evitarClick = false;
                return;
            }

            if (abreChat) {
                mostrarPanel(true);
            }
        });

        // Movimiento accesible con teclado.
        boton.addEventListener("keydown", evento => {
            const direcciones = {
                ArrowLeft: [-20, 0],
                ArrowRight: [20, 0],
                ArrowUp: [0, -20],
                ArrowDown: [0, 20]
            };

            if (evento.key === "Home") {
                evento.preventDefault();
                volverEsquina();
                return;
            }

            if (!direcciones[evento.key]) {
                return;
            }

            evento.preventDefault();

            const rect = raiz.getBoundingClientRect();
            const [dx, dy] = direcciones[evento.key];

            colocar(
                rect.left + dx,
                rect.top + dy
            );
        });
    }

    hacerMovible(abrir, true);
    hacerMovible(mover);

    window.addEventListener(
        "resize",
        mantenerVisible
    );

    window.visualViewport?.addEventListener(
        "resize",
        mantenerVisible
    );

    // ==========================================
    // 4. PREGUNTAS SUGERIDAS
    // ==========================================

    sugerencias.forEach(boton => {
        boton.addEventListener("click", () => {
            if (consultando) {
                return;
            }

            texto.value = boton.dataset.pregunta || "";
            texto.focus();
        });
    });

    // Enter envia; Shift + Enter crea otra linea.
    texto.addEventListener("keydown", evento => {
        if (
            evento.key === "Enter" &&
            !evento.shiftKey &&
            !evento.isComposing
        ) {
            evento.preventDefault();
            formulario.requestSubmit();
        }
    });

    // ==========================================
    // 5. MOSTRAR MENSAJES
    // ==========================================

    function agregarMensaje(contenido, esUsuario = false) {
        const mensaje = document.createElement("p");

        mensaje.className = "astro-chat-mensaje";

        if (esUsuario) {
            mensaje.classList.add("astro-chat-usuario");
        }

        // Nunca interpretar la respuesta como HTML.
        mensaje.textContent = contenido;

        mensajes.appendChild(mensaje);

        mensajes.scrollTop = mensajes.scrollHeight;
    }

    // ==========================================
    // FORMATO SEGURO DE RESPUESTAS DE NOVA
    // ==========================================

    function formatearEnLinea(contenido, destino) {
        // Reconoce negritas con **texto**.
        const partes = contenido.split(/(\*\*[^*]+\*\*)/g);

        partes.forEach(parte => {
            if (!parte) return;

            if (
                parte.startsWith("**") &&
                parte.endsWith("**")
            ) {
                const negrita = document.createElement("strong");

                negrita.textContent = parte.slice(2, -2);
                destino.appendChild(negrita);
            } else {
                destino.appendChild(
                    document.createTextNode(parte)
                );
            }
        });
    }

    function agregarRespuesta(nombre, respuesta) {
        const burbuja = document.createElement("div");

        burbuja.className =
            "astro-chat-mensaje astro-chat-formateado";

        const encabezado = document.createElement("strong");
        encabezado.textContent = `${nombre}:`;

        burbuja.appendChild(encabezado);

        let listaActual = null;
        let tipoLista = null;

        const lineas = respuesta
            .replace(/\r\n?/g, "\n")
            .split("\n");

        lineas.forEach(linea => {
            const contenido = linea.trim();

            if (!contenido) {
                listaActual = null;
                tipoLista = null;
                return;
            }

            const numerada = contenido.match(
                /^(\d+)[.)]\s+(.+)$/
            );

            const vineta = contenido.match(
                /^[-*•]\s+(.+)$/
            );

            if (numerada || vineta) {
                const tipo = numerada ? "ol" : "ul";

                if (!listaActual || tipoLista !== tipo) {
                    listaActual = document.createElement(tipo);
                    tipoLista = tipo;

                    if (numerada) {
                        listaActual.start = Number(numerada[1]);
                    }

                    burbuja.appendChild(listaActual);
                }

                const elementoLista = document.createElement("li");

                formatearEnLinea(
                    numerada ? numerada[2] : vineta[1],
                    elementoLista
                );

                listaActual.appendChild(elementoLista);
            } else {
                listaActual = null;
                tipoLista = null;

                const parrafo = document.createElement("p");

                formatearEnLinea(contenido, parrafo);
                burbuja.appendChild(parrafo);
            }
        });

        mensajes.appendChild(burbuja);
        mensajes.scrollTop = mensajes.scrollHeight;
    }


    function agregarBorrador(borrador) {
        const datos = borrador?.datos;
        let token = borrador?.token;
        let finalizado = false;

        const objetivos = {
            luna: "La Luna",
            jupiter: "Júpiter",
            saturno: "Saturno",
            marte: "Marte",
            espacio_profundo: "Espacio profundo",
            todo: "Un poco de todo"
        };

        if (
            typeof token !== "string" ||
            !datos ||
            !Object.hasOwn(objetivos, datos.objetivo) ||
            typeof datos.fecha !== "string" ||
            typeof datos.hora_inicio !== "string" ||
            typeof datos.hora_fin !== "string" ||
            !Number.isInteger(datos.cantidad_asistentes)
        ) {
            agregarMensaje("No se recibió un borrador válido.");
            return;
        }

        const tarjeta = document.createElement("section");
        tarjeta.className =
            "astro-chat-mensaje astro-chat-borrador";

        const encabezado = document.createElement("strong");
        encabezado.textContent = "Solicitud de observación";
        tarjeta.appendChild(encabezado);

        const campos = [
            ["Objetivo", objetivos[datos.objetivo]],
            ["Fecha", datos.fecha.split("-").reverse().join("/")],
            [
                "Horario (24 H)",
                `${datos.hora_inicio} a ${datos.hora_fin}`
            ],
            ["Asistentes", `${datos.cantidad_asistentes} personas`]
        ];

        campos.forEach(([etiqueta, valor]) => {
            const fila = document.createElement("div");
            fila.className = "astro-chat-borrador-fila";

            const nombre = document.createElement("span");
            nombre.textContent = etiqueta;

            const contenido = document.createElement("strong");
            contenido.textContent = valor;

            fila.append(nombre, contenido);
            tarjeta.appendChild(fila);
        });

        const instrucciones = document.createElement("p");
        instrucciones.className = "astro-chat-borrador-aviso";
        instrucciones.textContent =
            "El borrador es válido durante 10 minutos. " +
            "La solicitud requiere aprobación administrativa.";

        tarjeta.appendChild(instrucciones);

        const acciones = document.createElement("div");
        acciones.className = "astro-chat-borrador-acciones";

        const confirmar = document.createElement("button");
        confirmar.type = "button";
        confirmar.textContent = "Confirmar solicitud";
        confirmar.className = "astro-chat-confirmar";

        const descartar = document.createElement("button");
        descartar.type = "button";
        descartar.textContent = "Descartar";

        const estado = document.createElement("p");
        estado.className = "astro-chat-borrador-aviso";
        estado.setAttribute("role", "status");

        acciones.append(descartar, confirmar);
        tarjeta.append(acciones, estado);

        descartar.addEventListener("click", () => {
            if (finalizado) return;

            finalizado = true;
            token = null;

            confirmar.disabled = true;
            descartar.disabled = true;

            estado.textContent =
                "Borrador descartado. Si intentaste confirmarlo " +
                "anteriormente, comprueba tu perfil.";
        });

        confirmar.addEventListener("click", async () => {
            if (finalizado || consultando || !token) return;

            const csrf = formulario.querySelector(
                '[name="csrfmiddlewaretoken"]'
            )?.value;

            if (!csrf) {
                estado.textContent =
                    "No se pudo validar la sesión. Recarga la página.";
                return;
            }

            confirmar.disabled = true;
            descartar.disabled = true;

            cambiarEspera(true);

            estado.textContent = "Registrando solicitud...";

            const controlConfirmacion = new AbortController();

            const tiempoLimite = setTimeout(
                () => controlConfirmacion.abort(),
                45000
            );

            try {
                const respuesta = await fetch(
                    raiz.dataset.endpointConfirmar,
                    {
                        method: "POST",
                        credentials: "same-origin",
                        mode: "same-origin",
                        cache: "no-store",
                        redirect: "error",
                        headers: {
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                            "X-CSRFToken": csrf
                        },
                        body: JSON.stringify({
                            token: token,
                            confirmar: true
                        }),
                        signal: controlConfirmacion.signal
                    }
                );

                const resultado = await respuesta.json().catch(
                    () => ({})
                );

                if (
                    respuesta.ok &&
                    Number.isInteger(resultado.id)
                ) {
                    finalizado = true;
                    token = null;

                    estado.textContent =
                        `Solicitud #${resultado.id}: ` +
                        resultado.mensaje;

                    confirmar.textContent = "Registrada";

                } else if (respuesta.status === 400) {
                    finalizado = true;
                    token = null;

                    estado.textContent =
                        "No se pudo confirmar. El borrador puede " +
                        "haber expirado o ya no existir cupo. " +
                        "Revisa tu perfil antes de preparar otro.";

                } else if ([401, 403].includes(respuesta.status)) {
                    finalizado = true;
                    token = null;

                    estado.textContent =
                        "No se pudo autorizar la operación. " +
                        "Comprueba tu sesión y recarga la página.";

                } else if (respuesta.status === 429) {
                    estado.textContent =
                        "Límite de consultas alcanzado. " +
                        "Espera e intenta confirmar nuevamente.";

                } else {
                    throw new Error("Confirmación no verificada.");
                }

            } catch (error) {
                estado.textContent =
                    "No pudimos verificar el resultado. " +
                    "Reintenta con este mismo botón o revisa tu perfil.";

            } finally {
                clearTimeout(tiempoLimite);

                confirmar.disabled = finalizado;
                descartar.disabled = finalizado;

                cambiarEspera(false);
            }
        });

        mensajes.appendChild(tarjeta);
        mensajes.scrollTop = mensajes.scrollHeight;
    }

    function cambiarEspera(esperando) {
        consultando = esperando;

        enviar.disabled = esperando;
        texto.readOnly = esperando;

        enviar.textContent = esperando
            ? "Esperando..."
            : "Enviar";

        sugerencias.forEach(boton => {
            boton.disabled = esperando;
        });
    }

    // ==========================================
    // 6. CONSULTAR LA API DE NOVA
    // ==========================================

    formulario.addEventListener("submit", async evento => {
        evento.preventDefault();

        if (consultando) {
            return;
        }

        const pregunta = texto.value.trim();

        if (!pregunta || pregunta.length > 1500) {
            aviso.textContent =
                "Escribe una pregunta de hasta 1500 caracteres.";
            return;
        }

        const csrf = formulario.querySelector(
            '[name="csrfmiddlewaretoken"]'
        )?.value;

        if (!csrf) {
            aviso.textContent =
                "Falta la proteccion CSRF. Recarga la pagina.";
            return;
        }

        cambiarEspera(true);

        agregarMensaje(
            `Tú: ${pregunta}`,
            true
        );

        aviso.textContent = "NOVA está pensando...";

        controlador = new AbortController();

        const temporizador = setTimeout(() => {
            controlador.abort();
        }, 45000);

        try {
            const respuesta = await fetch(
                raiz.dataset.endpoint,
                {
                    method: "POST",
                    credentials: "same-origin",
                    mode: "same-origin",
                    cache: "no-store",
                    redirect: "error",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-CSRFToken": csrf
                    },
                    body: JSON.stringify({
                        mensaje: pregunta
                    }),
                    signal: controlador.signal
                }
            );

            const datos = await respuesta.json().catch(
                () => ({})
            );

            if (!respuesta.ok) {
                if ([401, 403].includes(respuesta.status)) {
                    throw new Error(
                        "No se pudo validar la peticion. " +
                        "Recarga la pagina."
                    );
                }

                if (respuesta.status === 429) {
                    throw new Error(
                        "Alcanzaste el limite de consultas. " +
                        "Intenta mas tarde."
                    );
                }

                if (respuesta.status === 400) {
                    throw new Error(
                        "Revisa el contenido de tu pregunta."
                    );
                }

                if ([502, 503, 504].includes(respuesta.status)) {
                    throw new Error(
                        "NOVA no esta disponible temporalmente."
                    );
                }

                throw new Error(
                    "Ocurrio un error al consultar el asistente."
                );
            }

            if (
                typeof datos.respuesta !== "string" ||
                !datos.respuesta.trim()
            ) {
                throw new Error(
                    "No se recibio una respuesta valida."
                );
            }

            const nombre = (
                typeof datos.nombre === "string" &&
                datos.nombre.trim()
            ) ? datos.nombre.trim() : "NOVA";

            titulo.textContent = `${nombre} | AstroUAM`;

            agregarRespuesta(
                nombre,
                datos.respuesta
            );

            if (datos.borrador) {
                agregarBorrador(datos.borrador);
            }

            texto.value = "";

            aviso.textContent =
                "Puedes realizar otra pregunta.";

        } catch (error) {
            if (error.name === "AbortError") {
                aviso.textContent =
                    "La consulta tardo demasiado. Intenta mas tarde.";
            } else if (error instanceof TypeError) {
                aviso.textContent =
                    "No se pudo conectar con AstroUAM.";
            } else {
                aviso.textContent = error.message;
            }

            // Conservar la pregunta para permitir reintentar.
        } finally {
            clearTimeout(temporizador);
            controlador = null;
            cambiarEspera(false);
        }
    });

    async function cargarHistorial() {
        const endpoint = raiz.dataset.endpointHistorial;

        if (!endpoint) return;

        cambiarEspera(true);

        const control = new AbortController();

        const limite = setTimeout(
            () => control.abort(),
            8000
        );

        try {
            const respuesta = await fetch(endpoint, {
                method: "GET",
                credentials: "same-origin",
                cache: "no-store",
                redirect: "error",
                signal: control.signal
            });

            if (!respuesta.ok) {
                throw new Error("Historial no disponible.");
            }

            const datos = await respuesta.json();

            for (const turno of datos.turnos || []) {
                agregarMensaje(`Tú: ${turno.pregunta}`, true);
                agregarRespuesta("NOVA", turno.respuesta);
            }

        } catch (error) {
            aviso.textContent =
                "No se pudo recuperar el historial.";
        } finally {
            clearTimeout(limite);
            cambiarEspera(false);
        }
    }

    elemento("limpiar")?.addEventListener("click", async () => {
        if (consultando) return;

        if (!window.confirm("¿Iniciar una nueva conversación?")) {
            return;
        }

        const csrf = formulario.querySelector(
            '[name="csrfmiddlewaretoken"]'
        )?.value;

        if (!csrf) return;

        cambiarEspera(true);

        try {
            const respuesta = await fetch(
                raiz.dataset.endpointHistorial,
                {
                    method: "DELETE",
                    credentials: "same-origin",
                    cache: "no-store",
                    redirect: "error",
                    headers: {
                        "X-CSRFToken": csrf
                    }
                }
            );

            if (!respuesta.ok) {
                throw new Error("No se pudo limpiar.");
            }

            mensajes.replaceChildren();

            agregarMensaje(
                "¡Hola! Soy NOVA. ¿En qué puedo ayudarte?"
            );

            aviso.textContent = "Nueva conversación iniciada.";

        } catch (error) {
            aviso.textContent =
                "No se pudo limpiar el historial.";
        } finally {
            cambiarEspera(false);
        }
    });

    // ==========================================
    // 7. INICIALIZACION
    // ==========================================

    window.addEventListener("pagehide", () => {
        controlador?.abort();
    });

    ajustarPantalla();

    raiz.hidden = false;

    volverEsquina();
    cargarHistorial();

})();