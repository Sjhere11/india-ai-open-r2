import os
import streamlit as st
import store
import genie
import tools

st.set_page_config(page_title="Twiggy Genie", page_icon="🥗", layout="wide")
st.title("🥗 Twiggy Genie")
st.caption("AI-powered food discovery and ordering prototype")

if "user" not in st.session_state:
    st.session_state.user = None
if "chat" not in st.session_state:
    st.session_state.chat = []

if st.session_state.user is None:
    st.subheader("Create account or sign in")
    login_tab, signup_tab = st.tabs(["Sign in", "Create account"])
    with login_tab:
        with st.form("login"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in")
        if submitted:
            try:
                token = store.login(username.strip(), password)
                st.session_state.user = store.user_for(token)
                st.rerun()
            except store.Refused as e:
                st.error(str(e))
    with signup_tab:
        with st.form("signup"):
            username = st.text_input("New username")
            password = st.text_input("New password (6+ characters)", type="password")
            city = st.selectbox("City", ["Hyderabad", "Bengaluru", "Mumbai", "Delhi", "Pune", "Chennai"])
            diet = st.selectbox("Diet", ["veg", "jain", "eggetarian", "nonveg"])
            allergens = st.multiselect("Allergens to avoid", ["peanut", "dairy", "gluten", "soy", "egg", "shellfish"])
            budget = st.number_input("Budget (₹)", min_value=50, value=500, step=50)
            submitted = st.form_submit_button("Create account")
        if submitted:
            try:
                token = store.signup(username.strip(), password, {
                    "city": city, "diet": diet, "allergens": allergens, "budget": budget
                })
                st.session_state.user = store.user_for(token)
                st.rerun()
            except store.Refused as e:
                st.error(str(e))
    st.stop()

user = st.session_state.user
with st.sidebar:
    st.subheader("Your food profile")
    st.write(f"**City:** {user['city']}")
    st.write(f"**Diet:** {user['diet']}")
    st.write(f"**Avoid:** {', '.join(user['allergens']) or 'None listed'}")
    st.write(f"**Budget:** ₹{user['budget']:.0f}")
    if st.button("Sign out"):
        st.session_state.user = None
        st.session_state.chat = []
        st.rerun()

search_tab, chat_tab, cart_tab = st.tabs(["🔎 Discover", "💬 Genie chat", "🛒 Cart"])

with search_tab:
    st.subheader("Find food")
    query = st.text_input("Dish, restaurant or cuisine")
    cuisine = st.text_input("Cuisine filter (optional)")
    max_price = st.number_input("Maximum dish price (₹)", min_value=0, value=1000, step=50)
    if st.button("Search", type="primary"):
        st.session_state.results = store.search_restaurants(
            user, query=query, cuisine=cuisine,
            max_price=max_price if max_price > 0 else None
        )["restaurants"]
    for restaurant in st.session_state.get("results", []):
        with st.container(border=True):
            st.markdown(f"**{restaurant['name']}** · ⭐ {restaurant['rating']:.1f}")
            for dish in restaurant["dishes"]:
                c1, c2 = st.columns([4, 1])
                c1.write(f"{dish['name']} — ₹{dish['price']:.0f} · ETA {dish['eta_min']} min")
                if c2.button("Add", key="add_" + dish["dish_id"]):
                    try:
                        store.add_to_cart(user, dish["dish_id"], 1)
                        st.success("Added to cart")
                    except store.Refused as e:
                        st.error(str(e))
    st.caption("The repository currently contains sample catalogue rows. Replace them with the official supplied dataset before claiming full catalogue coverage.")

with chat_tab:
    st.subheader("Talk to Genie")
    if not os.getenv("GROQ_API_KEY", "").strip():
        st.warning("Add GROQ_API_KEY in Streamlit app Secrets to enable AI chat. Discovery and cart features can still be tested.")
    for m in st.session_state.chat:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    prompt = st.chat_input("What would you like to eat?")
    if prompt:
        st.session_state.chat.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            if not os.getenv("GROQ_API_KEY", "").strip():
                answer = "AI chat is not configured. Add GROQ_API_KEY under Streamlit Secrets, or use the Discover tab."
                st.warning(answer)
            else:
                try:
                    events = list(genie.chat(user, prompt))
                    for event in events:
                        if event.get("type") == "tool":
                            with st.expander("Tool: " + event.get("name", "tool")):
                                st.json(event.get("result", {}))
                    replies = [e.get("text", "") for e in events if e.get("type") == "reply"]
                    answer = replies[-1] if replies else "I couldn't complete that request."
                    st.markdown(answer)
                except Exception as e:
                    answer = f"Genie is temporarily unavailable ({type(e).__name__})."
                    st.error(answer)
            st.session_state.chat.append({"role": "assistant", "content": answer})

with cart_tab:
    st.subheader("Your cart")
    cart = store.view_cart(user)
    if cart["items"]:
        st.dataframe(cart["items"], use_container_width=True, hide_index=True)
        st.metric("Total", f"₹{cart['total']:.2f}")
        if st.button("Preview order"):
            try:
                st.session_state.preview = tools.call(user, "preview_order", {})
            except store.Refused as e:
                st.error(str(e))
        preview = st.session_state.get("preview")
        if preview:
            st.write(preview["items"])
            st.write(f"**Confirm total: ₹{preview['total']:.2f}**")
            if preview.get("over_budget"):
                st.warning("This exceeds your preferred budget.")
            first_yes = st.checkbox("I confirm this order.")
            second_yes = True
            if preview.get("needs_large_order_confirmation"):
                second_yes = st.checkbox("I separately confirm this order above ₹2,000.")
            if st.button("Place order", disabled=not first_yes or not second_yes):
                try:
                    result = tools.call(user, "place_order", {
                        "confirmation_id": preview["confirmation_id"],
                        "confirm_large_order": bool(preview.get("needs_large_order_confirmation"))
                    })
                    st.session_state.pop("preview", None)
                    st.success(f"Order placed: {result['order_id']} · ₹{result['total']:.2f}")
                    st.rerun()
                except store.Refused as e:
                    st.error(str(e))
                    st.session_state.pop("preview", None)
    else:
        st.info("Your cart is empty. Add dishes from Discover.")

st.divider()
st.caption("Prototype only: orders and delivery status are simulated; no real restaurant receives an order.")
