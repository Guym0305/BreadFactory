(function () {
  const form = document.querySelector(".order-form");
  if (form) {
    const remaining = Number(form.dataset.remaining || 0);
    const inputs = Array.from(form.querySelectorAll(".qty-input"));
    const totals = Array.from(document.querySelectorAll("[data-total]"));
    const counts = Array.from(document.querySelectorAll("[data-count]"));
    const pending = document.querySelector("[data-cart-pending]");
    const message = document.querySelector("#order-message");
    const paymentInputs = Array.from(form.querySelectorAll('input[name="payment_method"]'));
    const payFieldset = form.querySelector(".pay-methods");
    const otherWrap = form.querySelector("[data-pay-other]");
    const otherInput = form.querySelector('input[name="payment_other"]');

    const showFormMessage = (text) => {
      if (!message) {
        return;
      }
      message.textContent = text;
      message.scrollIntoView({ block: "nearest", behavior: "smooth" });
    };

    const clearPaymentError = () => {
      if (payFieldset) {
        payFieldset.classList.remove("is-invalid");
      }
    };

    const valueOf = (input) => {
      const parsed = Number.parseInt(input.value, 10);
      return Number.isNaN(parsed) || parsed < 0 ? 0 : parsed;
    };

    const used = () => inputs.reduce((sum, input) => sum + valueOf(input), 0);
    const countsToward = (input) => input.dataset.counts !== "0";
    const counted = () =>
      inputs.reduce((sum, input) => sum + (countsToward(input) ? valueOf(input) : 0), 0);
    const lineMax = (input) => {
      const parsed = Number(input.max);
      return Number.isNaN(parsed) ? 99 : parsed;
    };

    const selectedPayment = () => {
      const chosen = paymentInputs.find((input) => input.checked);
      return chosen ? chosen.value : "";
    };

    const syncPaymentOther = () => {
      if (!otherWrap) {
        return;
      }
      const show = selectedPayment() === "other";
      otherWrap.classList.toggle("is-hidden", !show);
      if (otherInput) {
        otherInput.required = show;
        if (!show) {
          otherInput.value = "";
        }
      }
    };

    const render = () => {
      let amount = 0;
      const loaves = used();
      inputs.forEach((input) => {
        amount += Number(input.dataset.price) * valueOf(input);
      });
      const one = form.dataset.oneLoaf || "1 unit";
      const many = form.dataset.manyLoaves || "{n} units";
      const countText = loaves === 1 ? one : many.replaceAll("{n}", String(loaves));
      const totalText = `₪${Number.isInteger(amount) ? amount.toFixed(0) : amount.toFixed(2)}`;
      counts.forEach((node) => {
        node.textContent = countText;
      });
      totals.forEach((node) => {
        node.textContent = totalText;
      });
      if (pending) {
        const dirty = inputs.some((input) => String(valueOf(input)) !== String(input.dataset.saved ?? input.value));
        pending.hidden = !dirty;
      }
      const recap = document.querySelector("[data-recap-lines]");
      if (recap) {
        recap.replaceChildren();
        inputs.forEach((input) => {
          const qty = valueOf(input);
          if (qty < 1 || !input.dataset.name) {
            return;
          }
          const item = document.createElement("li");
          item.textContent = `${qty} × ${input.dataset.name}`;
          recap.appendChild(item);
        });
      }
      const fulfillment = document.querySelector("[data-fulfillment]");
      if (fulfillment) {
        const pickup = form.querySelector('input[name="fulfillment"][value="pickup"]');
        const deliveryChoice = form.querySelector('input[name="fulfillment"][value="delivery"]');
        if (pickup && pickup.checked) {
          fulfillment.textContent = form.dataset.pickupLabel || "Pickup";
        } else if (deliveryChoice && deliveryChoice.checked) {
          fulfillment.textContent = form.dataset.deliveryLabel || "Delivery";
        } else {
          fulfillment.textContent = "";
        }
      }
    };

    const clamp = (input) => {
      let next = valueOf(input);
      if (countsToward(input)) {
        const overflow = counted() - remaining;
        if (overflow > 0) {
          next -= overflow;
        }
      }
      const productId = input.dataset.productId;
      const maxTotal = Number(input.dataset.maxTotal);
      if (productId && !Number.isNaN(maxTotal)) {
        const siblingQty = inputs
          .filter((other) => other !== input && other.dataset.productId === productId)
          .reduce((sum, other) => sum + valueOf(other), 0);
        next = Math.min(next, Math.max(maxTotal - siblingQty, 0));
      }
      input.value = String(Math.max(Math.min(next, lineMax(input)), 0));
      render();
    };

    form.querySelectorAll(".step").forEach((button) => {
      button.addEventListener("click", () => {
        const input = button.parentElement.querySelector(".qty-input");
        const direction = Number(button.dataset.dir);
        const next = valueOf(input) + direction;
        if (next < 0 || next > lineMax(input)) {
          return;
        }
        if (direction > 0 && countsToward(input) && counted() >= remaining) {
          return;
        }
        if (direction > 0) {
          const productId = input.dataset.productId;
          const maxTotal = Number(input.dataset.maxTotal);
          if (productId && !Number.isNaN(maxTotal)) {
            const total = inputs
              .filter((other) => other.dataset.productId === productId)
              .reduce((sum, other) => sum + valueOf(other), 0);
            if (total >= maxTotal) {
              return;
            }
          }
        }
        input.value = String(next);
        render();
      });
    });

    inputs.forEach((input) => {
      input.addEventListener("input", () => {
        clamp(input);
      });
    });

    paymentInputs.forEach((input) => {
      input.addEventListener("change", () => {
        clearPaymentError();
        syncPaymentOther();
      });
    });

    form.querySelectorAll('input[name="fulfillment"]').forEach((input) => {
      input.addEventListener("change", render);
    });

    form.addEventListener(
      "invalid",
      (event) => {
        const target = event.target;
        if (!(target instanceof HTMLInputElement) || target.name !== "payment_method") {
          return;
        }
        showFormMessage(form.dataset.choosePayment || "Choose how you will pay.");
        if (payFieldset) {
          payFieldset.classList.add("is-invalid");
          payFieldset.scrollIntoView({ block: "center", behavior: "smooth" });
        }
      },
      true,
    );

    const productTotals = () => {
      const totals = new Map();
      inputs.forEach((input) => {
        const productId = input.dataset.productId;
        if (!productId) {
          return;
        }
        totals.set(productId, (totals.get(productId) || 0) + valueOf(input));
      });
      return totals;
    };

    const overProductLimit = () => {
      let bad = null;
      inputs.forEach((input) => {
        if (bad) {
          return;
        }
        const productId = input.dataset.productId;
        const maxTotal = Number(input.dataset.maxTotal);
        if (!productId || Number.isNaN(maxTotal)) {
          return;
        }
        const total = productTotals().get(productId) || 0;
        if (total > maxTotal) {
          bad = { input, maxTotal };
        }
      });
      return bad;
    };

    form.addEventListener("submit", (event) => {
      const submitter = event.submitter;
      if (submitter && submitter.dataset.skipValidate === "true") {
        return;
      }
      if (message) {
        message.textContent = "";
      }
      clearPaymentError();
      const over = overProductLimit();
      if (over) {
        event.preventDefault();
        clamp(over.input);
        over.input.focus();
        return;
      }
      if (used() < 1) {
        event.preventDefault();
        showFormMessage(form.dataset.chooseLoaf || "Choose at least one item.");
        return;
      }
      const method = selectedPayment();
      if (!method) {
        event.preventDefault();
        showFormMessage(form.dataset.choosePayment || "Choose how you will pay.");
        if (payFieldset) {
          payFieldset.classList.add("is-invalid");
          payFieldset.scrollIntoView({ block: "center", behavior: "smooth" });
        }
        const firstPayment = paymentInputs[0];
        if (firstPayment) {
          firstPayment.focus({ preventScroll: true });
        }
        return;
      }
      if (method === "other" && !(otherInput && otherInput.value.trim())) {
        event.preventDefault();
        showFormMessage(form.dataset.enterPaymentOther || "Enter how you will pay.");
        if (otherInput) {
          otherInput.focus();
        }
      }
    });

    syncPaymentOther();
    render();
  }

  document.querySelectorAll("[data-ingredients-toggle]").forEach((button) => {
    const panelId = button.getAttribute("aria-controls");
    const panel = panelId ? document.getElementById(panelId) : null;
    const icon = button.querySelector(".ingredients-toggle-icon");
    if (!panel) {
      return;
    }
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") === "true";
      const next = !open;
      button.setAttribute("aria-expanded", next ? "true" : "false");
      panel.hidden = !next;
      if (icon) {
        icon.textContent = next ? "−" : "+";
      }
      const expandedLabel = button.dataset.labelExpanded;
      const collapsedLabel = button.dataset.labelCollapsed;
      if (expandedLabel && collapsedLabel) {
        button.setAttribute("aria-label", next ? expandedLabel : collapsedLabel);
      }
    });
  });

  document.querySelectorAll(".add-cart").forEach((addForm) => {
    const input = addForm.querySelector(".qty-input");
    if (!input) {
      return;
    }
    const max = Number(addForm.dataset.remaining || input.max || 1);
    const valueOf = () => {
      const parsed = Number.parseInt(input.value, 10);
      return Number.isNaN(parsed) || parsed < 1 ? 1 : parsed;
    };
    const clamp = () => {
      const ceiling = Math.max(max, 1);
      input.value = String(Math.min(Math.max(valueOf(), 1), ceiling));
    };
    addForm.querySelectorAll(".step").forEach((button) => {
      button.addEventListener("click", () => {
        const next = valueOf() + Number(button.dataset.dir);
        if (next < 1 || next > max) {
          return;
        }
        input.value = String(next);
      });
    });
    input.addEventListener("input", clamp);
    addForm.addEventListener("submit", (event) => {
      clamp();
      if (valueOf() > max) {
        event.preventDefault();
        return;
      }
    });
  });

  document.querySelectorAll(".delivery-choice").forEach((choiceForm) => {
    choiceForm.querySelectorAll('input[name="delivery_date"]').forEach((input) => {
      input.addEventListener("change", () => {
        choiceForm.requestSubmit();
      });
    });
  });

  const touchMenu = window.matchMedia("(hover: none), (pointer: coarse)");
  document.querySelectorAll(".account-menu").forEach((menu) => {
    const button = menu.querySelector(".account-chip");
    if (!button) {
      return;
    }
    const setOpen = (open) => {
      menu.classList.toggle("is-open", open);
      button.setAttribute("aria-expanded", open ? "true" : "false");
    };
    button.addEventListener("click", () => {
      if (!touchMenu.matches) {
        return;
      }
      setOpen(!menu.classList.contains("is-open"));
    });
    document.addEventListener("click", (event) => {
      if (!menu.contains(event.target)) {
        setOpen(false);
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    });
  });
})();
