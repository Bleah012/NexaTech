"use strict";

const login = document.querySelector("[data-sign-in]");
login?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = login.querySelector("button");
    const feedback = login.querySelector("[data-session-message]");
    submit.disabled = true;
    feedback.textContent = "";
    try {
        const body = JSON.stringify(Object.fromEntries(new FormData(login)));
        const response = await fetch(login.dataset.signIn, {
            method: "POST", headers: { "Content-Type": "application/json" }, body,
        });
        if (!response.ok) {
            feedback.textContent = (await response.json()).message;
            return;
        }
        window.location.assign(login.dataset.redirect);
    } catch {
        feedback.textContent = "Could not sign in. Try again.";
    } finally {
        submit.disabled = false;
    }
});

const logout = document.querySelector("[data-sign-out]");
logout?.addEventListener("click", async () => {
    try {
        const response = await fetch(logout.dataset.signOut, {
            method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
        });
        if (response.ok) window.location.reload();
    } catch {
        logout.insertAdjacentText("afterend", " Could not sign out. Try again.");
    }
});
