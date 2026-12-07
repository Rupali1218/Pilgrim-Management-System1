import os
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Pilgrim Management System", page_icon="🙏", layout="wide")
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

st.markdown("""
<style>
.block-container{padding-top:1.5rem}
[data-testid="stMetric"]{background:#f5f8fb;border:1px solid #e6ebf1;padding:12px;border-radius:12px}
.hero{padding:1.2rem 1.5rem;border-radius:16px;background:linear-gradient(120deg,#12304a,#286b78);color:white;margin-bottom:1rem}
.hero h1{color:white;margin:0}.hero p{color:#e6f3f5;margin:.3rem 0 0}
</style>
""", unsafe_allow_html=True)

def api(path, method="GET", payload=None, auth=True, show_errors=True):
    headers={}
    if auth and st.session_state.get("token"):
        headers["Authorization"]="Token "+st.session_state.token
    try:
        r=requests.request(method,f"{API_BASE}/api/{path.lstrip('/')}",json=payload,headers=headers,timeout=25)
        try: data=r.json()
        except ValueError: data={"detail":r.text[:400]}
        if not r.ok:
            if show_errors:
                st.error(f"API error {r.status_code}: {data}")
            return None
        return data
    except requests.RequestException as e:
        if show_errors:
            st.error(f"Cannot connect to Django at {API_BASE}. Start the backend first. {e}")
        return None

def rows(path):
    d=api(path)
    if isinstance(d,list): return d
    if isinstance(d,dict): return d.get("results",[])
    return []

def rupees(v):
    try:return f"₹{float(v):,.2f}"
    except:return str(v)

def login():
    st.markdown('<div class="hero"><h1>🙏 Pilgrim Management System</h1><p>Manage pilgrim journeys, bookings and operations in one place.</p></div>',unsafe_allow_html=True)
    left,right=st.columns([1.1,1])
    with left:
        st.subheader("Welcome")
        st.write("A role-based pilgrimage operations platform powered by Django REST Framework and Streamlit.")
        st.info("Start Django first, then sign in here.")
        st.caption("API: "+API_BASE+"/api/")
    with right:
        st.subheader("Sign in")
        with st.form("login_form"):
            username=st.text_input("Username")
            password=st.text_input("Password",type="password")
            go=st.form_submit_button("Login",type="primary",use_container_width=True)
        if go:
            d=api("auth/login/","POST",{"username":username,"password":password},auth=False)
            if d and d.get("token"):
                st.session_state.token=d["token"]
                st.session_state.username=username
                st.session_state.logged_in=True
                st.rerun()
    with st.expander("Local demo accounts"):
        st.code("Admin: admin / demo12345\nStaff: staff1 / demo12345\nPilgrim: ramesh / demo12345\nPilgrim: sunita / demo12345")
    with st.expander("New pilgrim registration"):
        with st.form("register_form"):
            c1,c2=st.columns(2)
            u=c1.text_input("Username",key="new_u")
            pw=c2.text_input("Password (minimum 6 characters)",type="password",key="new_pw")
            name=c1.text_input("Full name")
            phone=c2.text_input("Phone – 10 digits")
            dob=c1.date_input("Date of birth")
            nationality=c2.text_input("Nationality",value="Indian")
            submit=st.form_submit_button("Register")
        if submit:
            d=api("auth/register/","POST",{"username":u,"password":pw,"full_name":name,"phone":phone,"date_of_birth":str(dob),"nationality":nationality},auth=False)
            if d: st.success("Registration successful. Please log in.")

def main():
    if not st.session_state.get("logged_in"):
        login(); return
    summary=api("reports/summary/", show_errors=False)
    role="STAFF" if summary is not None else "PILGRIM"
    with st.sidebar:
        st.markdown("## 🙏 Pilgrim PMS")
        st.caption(f'{st.session_state.get("username")} · {role}')
        nav=["Dashboard","Packages","Bookings","Payments","Documents","Batches","Transport","My Profile"]
        if role=="STAFF": nav += ["Accommodation"]
        page=st.radio("Navigation",nav,label_visibility="collapsed")
        if st.button("Logout",use_container_width=True):
            for k in ["token","username","logged_in"]: st.session_state.pop(k,None)
            st.rerun()
    st.markdown(f'<div class="hero"><h1>{page}</h1><p>Pilgrim Management System · {role}</p></div>',unsafe_allow_html=True)
    if page=="Dashboard": dashboard(role,summary)
    elif page=="Packages": packages(role)
    elif page=="Bookings": bookings(role)
    elif page=="Payments": payments(role)
    elif page=="Documents": documents(role)
    elif page=="Batches": batches(role)
    elif page=="Transport": transport(role)
    elif page=="Accommodation": accommodation()
    elif page=="My Profile": profile()

def dashboard(role,s):
    if role=="STAFF" and s:
        counts=s.get("bookings_by_status",{})
        a,b,c,d=st.columns(4)
        a.metric("Total pilgrims",s.get("pilgrims_total",0))
        b.metric("Pending bookings",counts.get("PENDING",0))
        c.metric("Confirmed bookings",counts.get("CONFIRMED",0))
        d.metric("Verified revenue",rupees(s.get("revenue_verified",0)))
        e,f=st.columns(2)
        e.metric("Payments awaiting review",s.get("payments_waiting_verification",0))
        f.metric("Documents awaiting review",s.get("documents_waiting_verification",0))
        st.subheader("Package seat availability")
        if s.get("packages"): st.dataframe(pd.DataFrame(s["packages"]),use_container_width=True,hide_index=True)
        st.subheader("Travel batches")
        if s.get("batches"): st.dataframe(pd.DataFrame(s["batches"]),use_container_width=True,hide_index=True)
    else:
        bs=rows("bookings/"); ps=rows("packages/"); pays=rows("payments/"); docs=rows("documents/")
        a,b,c,d=st.columns(4)
        a.metric("My bookings",len(bs)); b.metric("Packages",len(ps)); c.metric("Payments",len(pays)); d.metric("Documents",len(docs))
        st.subheader("My bookings")
        if bs: st.dataframe(pd.DataFrame(bs),use_container_width=True,hide_index=True)
        else: st.info("No bookings yet. Browse packages to get started.")

def packages(role):
    data=rows("packages/")
    st.subheader("Pilgrimage packages")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    else: st.info("No packages available.")
    if role=="STAFF":
        with st.expander("Create package"):
            with st.form("package_create"):
                name=st.text_input("Package name"); desc=st.text_area("Description")
                price=st.number_input("Price (₹)",min_value=1.0,step=500.0)
                c1,c2=st.columns(2); start=c1.date_input("Start date"); end=c2.date_input("End date")
                capacity=st.number_input("Capacity",min_value=1,step=1)
                active=st.checkbox("Active",True)
                if st.form_submit_button("Create"):
                    d=api("packages/","POST",{"name":name,"description":desc,"price":str(price),"start_date":str(start),"end_date":str(end),"capacity":int(capacity),"is_active":active})
                    if d: st.success("Package created."); st.rerun()
    elif data:
        opts={f'#{p["id"]} {p["name"]} · {rupees(p["price"])} · {p.get("seats_left")} seats left':p["id"] for p in data}
        with st.form("book_package"):
            choice=st.selectbox("Select package",list(opts))
            if st.form_submit_button("Book package",type="primary"):
                d=api("bookings/","POST",{"package":opts[choice]})
                if d: st.success(f'Booking #{d.get("id")} created.'); st.rerun()

def bookings(role):
    data=rows("bookings/")
    st.subheader("Bookings")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    else: st.info("No bookings found.")
    if data:
        opts={f'Booking #{x["id"]} · {x.get("pilgrim_name","")} · {x.get("package_name","")} · {x.get("status")}':x["id"] for x in data}
        label=st.selectbox("Choose booking",list(opts)); bid=opts[label]
        c1,c2,c3=st.columns(3)
        if role=="STAFF":
            if c1.button("Confirm booking"):
                if api(f"bookings/{bid}/confirm/","POST",{}): st.success("Booking confirmed."); st.rerun()
            batches_data=rows("batches/")
            if batches_data:
                bm={f'{x["id"]} · {x["name"]}':x["id"] for x in batches_data}
                batch_label=c2.selectbox("Batch",list(bm))
                if c2.button("Assign batch"):
                    if api(f"bookings/{bid}/assign-batch/","POST",{"batch":bm[batch_label]}): st.success("Batch assigned."); st.rerun()
        if c3.button("Cancel booking"):
            if api(f"bookings/{bid}/cancel/","POST",{}): st.success("Booking cancelled."); st.rerun()

def payments(role):
    data=rows("payments/")
    st.subheader("Payments")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    bookings_data=rows("bookings/")
    if role=="PILGRIM" and bookings_data:
        with st.expander("Submit payment"):
            bm={f'Booking #{b["id"]} · {b.get("package_name")} · balance {rupees(b.get("balance"))}':b["id"] for b in bookings_data}
            with st.form("pay_form"):
                b=st.selectbox("Booking",list(bm)); amount=st.number_input("Amount (₹)",min_value=0.01,step=500.0)
                method=st.selectbox("Method",["UPI","CASH","CARD","BANK"]); ref=st.text_input("Reference")
                if st.form_submit_button("Submit payment"):
                    d=api("payments/","POST",{"booking":bm[b],"amount":str(amount),"method":method,"reference":ref})
                    if d: st.success("Payment sent for verification."); st.rerun()
    if role=="STAFF" and data:
        pending=[x for x in data if x.get("status")=="PENDING"]
        if pending:
            pm={f'Payment #{p["id"]} · Booking #{p["booking"]} · {rupees(p["amount"])}':p["id"] for p in pending}
            label=st.selectbox("Pending payment",list(pm)); pid=pm[label]
            c1,c2=st.columns(2)
            if c1.button("Verify payment",type="primary"):
                if api(f"payments/{pid}/verify/","POST",{}): st.success("Payment verified."); st.rerun()
            if c2.button("Reject payment"):
                if api(f"payments/{pid}/reject/","POST",{}): st.success("Payment rejected."); st.rerun()

def documents(role):
    data=rows("documents/")
    st.subheader("Documents")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    if role=="PILGRIM":
        with st.expander("Submit document details"):
            with st.form("doc_form"):
                typ=st.selectbox("Type",["PASSPORT","PHOTO","ID_PROOF","MEDICAL_CERT","VACCINATION"])
                number=st.text_input("Document number (passport required)")
                expiry=st.date_input("Passport expiry") if typ=="PASSPORT" else None
                if st.form_submit_button("Submit"):
                    payload={"doc_type":typ,"document_number":number}
                    if expiry: payload["expiry_date"]=str(expiry)
                    d=api("documents/","POST",payload)
                    if d: st.success("Document details submitted."); st.rerun()
    elif data:
        pending=[x for x in data if x.get("status")=="PENDING"]
        if pending:
            dm={f'Document #{x["id"]} · pilgrim #{x["pilgrim"]} · {x["doc_type"]}':x["id"] for x in pending}
            label=st.selectbox("Pending document",list(dm)); did=dm[label]
            a,b=st.columns(2)
            if a.button("Verify document"):
                if api(f"documents/{did}/verify/","POST",{}): st.success("Document verified."); st.rerun()
            reason=st.text_input("Rejection reason")
            if b.button("Reject document"):
                if api(f"documents/{did}/reject/","POST",{"remarks":reason}): st.success("Document rejected."); st.rerun()

def batches(role):
    data=rows("batches/")
    st.subheader("Travel batches")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    if role=="STAFF":
        ps=rows("packages/")
        if ps:
            pm={f'{p["id"]} · {p["name"]}':p["id"] for p in ps}
            with st.expander("Create batch"):
                with st.form("batch_form"):
                    p=st.selectbox("Package",list(pm)); name=st.text_input("Batch name")
                    dep=st.date_input("Departure date"); cap=st.number_input("Capacity",min_value=1,step=1)
                    leader=st.text_input("Leader name"); phone=st.text_input("Leader phone")
                    if st.form_submit_button("Create batch"):
                        d=api("batches/","POST",{"package":pm[p],"name":name,"departure_date":str(dep),"capacity":int(cap),"leader_name":leader,"leader_phone":phone})
                        if d: st.success("Batch created."); st.rerun()

def transport(role):
    data=rows("transports/")
    st.subheader("Transport arrangements")
    if data: st.dataframe(pd.DataFrame(data),use_container_width=True,hide_index=True)
    if role=="STAFF":
        bs=rows("batches/")
        if bs:
            bm={f'{b["id"]} · {b["name"]}':b["id"] for b in bs}
            with st.expander("Add transport"):
                with st.form("transport_form"):
                    b=st.selectbox("Batch",list(bm)); mode=st.selectbox("Mode",["FLIGHT","BUS","TRAIN"])
                    origin=st.text_input("From city"); dest=st.text_input("To city")
                    dd=st.date_input("Departure date"); dt=st.time_input("Departure time")
                    ad=st.date_input("Arrival date"); at=st.time_input("Arrival time")
                    details=st.text_input("Vehicle details")
                    if st.form_submit_button("Save transport"):
                        import datetime
                        dep=datetime.datetime.combine(dd,dt); arr=datetime.datetime.combine(ad,at)
                        d=api("transports/","POST",{"batch":bm[b],"mode":mode,"from_city":origin,"to_city":dest,"departure_time":dep.isoformat(),"arrival_time":arr.isoformat(),"vehicle_details":details})
                        if d: st.success("Transport added."); st.rerun()

def accommodation():
    st.subheader("Accommodation")
    stays=rows("batch-stays/"); hotels=rows("accommodations/")
    if stays: st.dataframe(pd.DataFrame(stays),use_container_width=True,hide_index=True)
    with st.expander("Add accommodation"):
        with st.form("hotel_form"):
            name=st.text_input("Hotel / Dharamshala"); city=st.text_input("City")
            address=st.text_area("Address"); cap=st.number_input("Capacity",min_value=1,step=1)
            if st.form_submit_button("Add property"):
                d=api("accommodations/","POST",{"name":name,"city":city,"address":address,"capacity":int(cap)})
                if d: st.success("Accommodation added."); st.rerun()
    bs=rows("batches/")
    if hotels and bs:
        with st.expander("Assign accommodation to batch"):
            hm={f'{h["id"]} · {h["name"]}':h["id"] for h in hotels}; bm={f'{b["id"]} · {b["name"]}':b["id"] for b in bs}
            with st.form("stay_form"):
                h=st.selectbox("Property",list(hm)); b=st.selectbox("Batch",list(bm))
                ci=st.date_input("Check-in"); co=st.date_input("Check-out")
                if st.form_submit_button("Assign stay"):
                    d=api("batch-stays/","POST",{"accommodation":hm[h],"batch":bm[b],"check_in":str(ci),"check_out":str(co)})
                    if d: st.success("Stay assigned."); st.rerun()

def profile():
    d=api("pilgrims/")
    if isinstance(d,list) and d: st.json(d[0])
    elif isinstance(d,dict) and d.get("results"): st.json(d["results"][0])
    else: st.info("No profile found.")

if "logged_in" not in st.session_state: st.session_state.logged_in=False
main()
