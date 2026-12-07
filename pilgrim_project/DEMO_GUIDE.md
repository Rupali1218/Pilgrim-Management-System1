# Demo Guide (Hinglish): live demo me kaise samjhana hai

Ye file tumhari taiyari ke liye hai. Chaho to GitHub pe mat daalna.

## 1. Demo ka order (10 min)

1. `./run_demo.sh` ya `run_demo.bat` chalao, browser me http://127.0.0.1:8000/ kholo.
2. **ramesh** se login karo, `/api/packages/` dikhao (seats_left dikhta hai).
3. `/api/bookings/` pe package 1 book karo: status PENDING, total_amount package ki price.
4. Wahi booking dobara karo: "already has a booking" error.
5. `/api/payments/` me 20000 daalo, phir 50000 daalo: total price se zyada ho gaya to error.
6. `/api/documents/` me PASSPORT (number aur expiry ke saath), PHOTO, MEDICAL_CERT daalo.
7. **staff1** se login: payment aur teeno documents verify karo.
8. Confirm karne ki koshish **verify se pehle** karo: error batata hai kya baaki hai (payment ya documents). Phir verify ke baad confirm.
9. `assign-batch` me `{"batch": 1}` bhejo, phir `/api/batches/1/members/` dikhao.
10. `/api/reports/summary/` dikhao (dashboard), phir `python manage.py test` (45 tests).

## 2. Har file ek line me

- **models.py**: tables aur business rules. `confirm()`, `cancel()`, `assign_batch()` yahin hain.
- **serializers.py**: input check (phone, dates, seat, payment limit).
- **views.py**: kaun kya dekh sakta hai (role ke hisaab se queryset), aur actions (confirm, verify...).
- **permissions.py**: staff-only check.
- **tests.py**: har rule ka test.

## 3. Interviewer ke possible sawaal aur jawab

**Q: Last seat do log ek saath book karein to?**
Booking banate waqt package row ko lock karte hain (`select_for_update`) aur seat dobara check karte hain. Ek hi booking banti hai, dusre ko "No seats left". PostgreSQL pe ye lock asli me kaam karta hai; SQLite demo ke liye hai.

**Q: Booking confirm hone ki shart kya hai?**
Poora paisa VERIFIED payments me aaye, passport, photo, medical certificate verified ho, aur passport trip khatam hone ke 6 mahine baad tak valid ho. Ye sab `Booking.confirm()` me hai, isliye API ho ya admin panel, rule same rehta hai.

**Q: Pending payment ko paid kyun nahi gina?**
Paid amount sirf VERIFIED payments ka sum hai, kyunki staff ne bank/UPI me paisa check nahi kiya hota. Lekin overpayment rokne ke liye pending + verified dono ginte hain.

**Q: Cancel karne par seat kaise free hoti hai?**
Seat count me CANCELLED bookings ginti nahi hoti. Cancel par batch bhi None ho jata hai, to batch ki seat bhi free.

**Q: Pilgrim doosre ka data kaise nahi dekh sakta?**
Har ViewSet ka `get_queryset` role se filter karta hai. Doosre ki cheez pe 404 aata hai.

**Q: Hotel overbooking kaise roki?**
Same hotel ke jin batches ki dates overlap karti hain, unki capacity jod kar hotel capacity se compare karte hain.

**Q: Aage kya add karoge?**
Payment gateway aur refund, family booking, SMS/email alerts, visa tracking, front-end, PostgreSQL aur cloud file storage.

## 4. Aaj raat 30 min

`models.py` me `Booking` class (confirm, cancel, assign_batch) aur `serializers.py` me `BookingSerializer` ek baar padho. Jo samajh na aaye, mujhse poochho.
